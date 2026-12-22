"""Fault-inject snapshot cancellation and prove cleanup only for this run's backend."""
from pathlib import Path
import atexit
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import time
import uuid

if sys.flags.optimize:
    raise SystemExit("PYTHONOPTIMIZE 会删除故障验收断言，必须取消设置")

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[3]
PG_BIN_DIR = os.environ.get("PG_BIN_DIR", r"C:\Work\application\PostgreSQL\16\bin")
PG_RESTORE = Path(PG_BIN_DIR) / "pg_restore.exe"
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "scripts/db"))
from app.config import get_settings
import temp_db

SOURCE = Path(os.environ.get("BACKUP_SOURCE_OVERRIDE", str(ROOT / "scripts/db/backup-postgres.ps1")))
RUN_TAG = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
CANCEL_THROW = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  if (($ArgumentList -join ' ') -match 'pg_cancel_backend') { throw 'simulated cancel failure' }
  return Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
}
'''
CANCEL_EMPTY = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  if (($ArgumentList -join ' ') -match 'pg_cancel_backend') {
    return [pscustomobject]@{ ExitCode=0; Stdout=''; Stderr=''; StdoutLines=@() }
  }
  return Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
}
'''
CANCEL_WRONG_INSTANCE = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  if (($ArgumentList -join ' ') -match 'pg_cancel_backend') {
    return [pscustomobject]@{ ExitCode=0; Stdout='9999999999999999999|t'; Stderr=''; StdoutLines=@('9999999999999999999|t') }
  }
  return Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
}
'''
GONE_WRONG_THEN_RIGHT = r'''
$script:testBackendPolls = 0
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  $joined = $ArgumentList -join ' '
  if ($joined -match 'SELECT count\(\*\)') {
    $script:testBackendPolls++
    if ($script:testBackendPolls -eq 1) {
      return [pscustomobject]@{ ExitCode=0; Stdout='9999999999999999999|0'; Stderr=''; StdoutLines=@('9999999999999999999|0') }
    }
  }
  return Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
}
'''
PRIMARY_AND_CLEANUP = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  $joined = $ArgumentList -join ' '
  if ($joined -match '--snapshot') { throw 'simulated primary dump failure' }
  if ($joined -match 'pg_cancel_backend') { throw 'simulated cancel failure' }
  return Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
}
'''
PRE_FREEZE_CORRUPT = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  $res = Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
  if ($res.ExitCode -eq 0 -and (Split-Path -Leaf $FilePath) -eq 'pg_dump.exe') {
    $fIdx = [Array]::IndexOf($ArgumentList, '-f')
    if ($fIdx -ge 0 -and $fIdx + 1 -lt $ArgumentList.Count) {
      $target = $ArgumentList[$fIdx + 1].Trim('"')
      $bytes = [System.IO.File]::ReadAllBytes($target)
      # 必须破坏 PGDMP 魔数首字节保证 pg_restore 确定性拒绝（中点字节可能落在未压缩区被忽略，导致偶发假绿）。
      $bytes[0] = $bytes[0] -bxor 0xFF
      [System.IO.File]::WriteAllBytes($target, $bytes)
      [Console]::Out.WriteLine('TEST_PG_DUMP_CORRUPT_INJECTED=1')
      [Console]::Out.Flush()
    } else {
      throw 'TEST_PG_DUMP_CORRUPT mock could not locate -f target'
    }
  }
  return $res
}
'''
POST_DECODE_TAMPER = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  $res = Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
  if ($res.ExitCode -eq 0 -and (Split-Path -Leaf $FilePath) -eq 'pg_restore.exe') {
    $target = $ArgumentList[$ArgumentList.Count - 1].Trim('"')
    $preBytes = [System.IO.File]::ReadAllBytes($target)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { $preHash = ([System.BitConverter]::ToString($sha.ComputeHash($preBytes))).Replace('-', '') } finally { $sha.Dispose() }
    [Console]::Out.WriteLine("TEST_PRE_TAMPER_SHA256=$preHash")
    [Console]::Out.Flush()
    $tBytes = [byte[]]$preBytes.Clone()
    $idx = [Math]::Floor($tBytes.Length / 2)
    $tBytes[$idx] = $tBytes[$idx] -bxor 0xFF
    try {
      [System.IO.File]::WriteAllBytes($target, $tBytes)
      [Console]::Out.WriteLine('TEST_TAMPER_WRITE_SUCCEEDED=1')
    } catch [System.IO.IOException] {
      [Console]::Out.WriteLine('TEST_TAMPER_WRITE_BLOCKED=1')
    }
    [Console]::Out.Flush()
  }
  return $res
}
'''
POSTCHECK_QUARANTINE_MOCK = r'''
$script:testStreamHashCalls = 0
function Get-OpenStreamSha256 {
  param([System.IO.Stream]$Stream)
  $script:testStreamHashCalls++
  $Stream.Position = 0
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try { $hex = ([System.BitConverter]::ToString($sha.ComputeHash($Stream))).Replace('-', '') } finally { $sha.Dispose() }
  if ($script:testStreamHashCalls -ge 4) { return ('0' * 64) }
  return $hex
}
'''
PASS_THROUGH = r'''
function Invoke-NativeProcessWithTimeout {
  param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds)
  return Invoke-NativeProcessWithTimeoutCore @PSBoundParameters
}
'''
SCENARIOS = (
    ("cancel-failure", CANCEL_THROW, ("-WhatIf",), ("simulated cancel failure",)),
    ("retention-after-failure", CANCEL_THROW, (), ("simulated cancel failure",)),
    ("pre-freeze-corrupt", PRE_FREEZE_CORRUPT, (), ("缺少 PGDMP 魔数", "TEST_PG_DUMP_CORRUPT_INJECTED=1")),
    ("post-decode-tamper-window", POST_DECODE_TAMPER, (), ()),
    ("retention-finalpath-invalid", PASS_THROUGH, (), ("final_artifact_invalid_before_retention",)),
    ("retention-finalpath-partial-trunc", PASS_THROUGH, (), ("final_artifact_invalid_before_retention",)),
    ("post-publish-tamper-window", PASS_THROUGH, (), ()),
    ("post-publish-pre-open-corrupt", PASS_THROUGH, (), ("final_artifact_invalid_before_retention",)),
    ("post-publish-quarantine-still-locked", PASS_THROUGH, (), ("final_artifact_invalid_before_retention",)),
    ("retention-postcheck-quarantine", PASS_THROUGH + "\n" + POSTCHECK_QUARANTINE_MOCK, (), ("final_artifact_invalid_after_retention",)),
    ("retention-delete-failure", PASS_THROUGH, (), ("retention_cleanup_failed",)),
    ("staged-kill-before-publish", PASS_THROUGH, (), ()),
    ("timeout-fallback", PASS_THROUGH, (), ("TEST_TIMEOUT_KILLED=1",)),
    ("empty-receipt", CANCEL_EMPTY, ("-WhatIf",), ("cancel_receipt_unconfirmed",)),
    ("wrong-instance", CANCEL_WRONG_INSTANCE, ("-WhatIf",), ("cancel_receipt_unconfirmed",)),
    ("gone-wrong-then-right", GONE_WRONG_THEN_RIGHT, ("-WhatIf",), ("backend_gone_receipt_unconfirmed",)),
    (
        "primary-and-cleanup",
        PRIMARY_AND_CLEANUP,
        (),
        ("primary=simulated primary dump failure", "cleanup=", "simulated cancel failure"),
    ),
    (
        "snapshot-temp-delete-failure",
        PASS_THROUGH,
        ("-WhatIf",),
        ("snapshot_temp_file_delete_failed",),
    ),
)
RETENTION_BASELINE_SCENARIOS = {
    "retention-after-failure",
    "pre-freeze-corrupt",
    "post-decode-tamper-window",
    "retention-finalpath-invalid",
    "retention-finalpath-partial-trunc",
    "post-publish-tamper-window",
    "post-publish-pre-open-corrupt",
    "post-publish-quarantine-still-locked",
    "retention-postcheck-quarantine",
    "retention-delete-failure",
    "staged-kill-before-publish",
}
# 只有明确注入取消失败/回执异常/强杀超时的场景才允许被测脚本遗留后端并由测试兜底取消；
# 其余场景若 script_leftovers 非空必须在测试兜底前直接判失败，禁止测试兜底掩盖生产清理回归。
BACKEND_LEFTOVER_EXPECTED = {
    "cancel-failure",
    "retention-after-failure",
    "timeout-fallback",
    "empty-receipt",
    "wrong-instance",
    "primary-and-cleanup",
}

valid_names = {row[0] for row in SCENARIOS}
requested = os.environ.get("BACKUP_SCENARIO", "")
if requested and requested not in valid_names:
    raise SystemExit(f"BACKUP_SCENARIO 非法：{requested!r}；可选 {sorted(valid_names)}")

fault_db_url = temp_db.create_temp_db("verify", seed=False)
fault_db_token = os.environ.pop("TEMP_DB_OWNER_TOKEN")
fault_db_oid = int(os.environ.pop("TEMP_DB_OWNER_OID"))
os.environ.pop("TEMP_DB_URL", None)
fault_base_url = temp_db.make_url(fault_db_url)
fault_db_name = fault_base_url.database
_fault_db_dropped = False
_drop_forbidden_reasons = set()


def _drop_fault_db():
    global _fault_db_dropped
    if _fault_db_dropped:
        return
    if _drop_forbidden_reasons:
        raise RuntimeError(f"refusing temp DB FORCE DROP with unconfirmed process trees: {sorted(_drop_forbidden_reasons)}")
    temp_db.drop_temp_db(fault_db_url, fault_db_token, fault_db_oid)
    _fault_db_dropped = True


def _drop_fault_db_at_exit():
    already = _fault_db_dropped
    try:
        _drop_fault_db()
        if not already and _fault_db_dropped:
            print(f"fault_temp_db_dropped={fault_db_name}", flush=True)
    except BaseException as exc:
        print(f"FAULT_TEMP_DB_RETAINED_OR_DROP_FAILED={exc}", file=sys.stderr, flush=True)


# 建库后立即注册兜底清理，再进行任何数据库端点查询，消除初始化异常漏库窗口。
atexit.register(_drop_fault_db_at_exit)

_fault_ep_engine = create_engine(fault_db_url)
try:
    with _fault_ep_engine.connect() as _c:
        _ep = _c.execute(text("SELECT host(inet_server_addr()), inet_server_port(), current_user")).one()
finally:
    _fault_ep_engine.dispose()
base_common_args = [
    "-Database", fault_db_name, "-DbHost", str(_ep[0]), "-Port", str(int(_ep[1])), "-Username", str(_ep[2]),
    "-PgBinDir", PG_BIN_DIR, "-DeploymentId", "round19-fault", "-EnvFile", str(ROOT / ".env"),
]
child_password = str(fault_base_url.password) if fault_base_url.password else None


def _verify_frozen_identity(conn, system_identifier, server_address, server_port):
    identity = conn.execute(
        text("SELECT system_identifier,host(inet_server_addr()),inet_server_port() FROM pg_control_system()")
    ).one()
    actual = (str(identity[0]), str(identity[1]), int(identity[2]))
    expected = (system_identifier, server_address, server_port)
    if actual != expected:
        raise RuntimeError(f"observer connected to wrong instance/endpoint: {actual} != {expected}")


def snapshot_rows(engine, application_name, backend_pid, system_identifier, server_address, server_port):
    """Query only the frozen instance and numeric endpoint reported by this exact run."""
    with engine.connect() as conn:
        _verify_frozen_identity(conn, system_identifier, server_address, server_port)
        return conn.execute(
            text(
                "SELECT pid,application_name FROM pg_stat_activity "
                "WHERE application_name=:app AND pid=:pid"
            ),
            {"app": application_name, "pid": backend_pid},
        ).all()


def cancel_owned_rows(engine, rows, system_identifier, server_address, server_port):
    for row in rows:
        with engine.begin() as conn:
            _verify_frozen_identity(conn, system_identifier, server_address, server_port)
            conn.execute(
                text(
                    "SELECT pg_cancel_backend(pid) FROM pg_control_system(),pg_stat_activity "
                    "WHERE system_identifier=:sid AND host(inet_server_addr())=:address "
                    "AND inet_server_port()=:port AND pid=:pid AND application_name=:app"
                ),
                {
                    "sid": system_identifier, "address": server_address, "port": server_port,
                    "pid": row.pid, "app": row.application_name,
                },
            )


def confirm_backend_gone(engine, application_name, backend_pid, system_identifier, server_address, server_port):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if not snapshot_rows(engine, application_name, backend_pid, system_identifier, server_address, server_port):
            return
        time.sleep(0.1)
    raise RuntimeError(f"owned backend did not disappear after fallback cancel: {backend_pid}")


def _decode_console(raw):
    if isinstance(raw, str):
        return raw
    raw = raw or b""
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def run_injected(argv, timeout, env):
    """Run behind launch gate in a kill-on-close Job; forbid DROP until Job proven empty, closed and output read."""
    run_key = f"run:{uuid.uuid4().hex}"
    _drop_forbidden_reasons.add(run_key)
    out_fd, out_name = tempfile.mkstemp(prefix="inj-stdout-", suffix=".log")
    err_fd, err_name = tempfile.mkstemp(prefix="inj-stderr-", suffix=".log")
    os.close(out_fd)
    os.close(err_fd)
    out_path, err_path = Path(out_name), Path(err_name)
    gate_dir = Path(tempfile.mkdtemp(prefix="inj-gate-"))
    launch_gate = gate_dir / "launch_gate"
    gate_python = getattr(sys, "_base_executable", None) or sys.executable
    launch_command = [gate_python, "-I", "-S", "-c", temp_db._WINDOWS_LAUNCH_GATE, str(launch_gate), *argv]
    timed_out = False
    job = None
    finished_cleanly = False
    try:
        with open(out_path, "wb") as out_f, open(err_path, "wb") as err_f:
            proc = subprocess.Popen(launch_command, stdout=out_f, stderr=err_f, env=env)
            job = temp_db._WindowsJob(proc)
            launch_gate.touch()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                job.terminate()
            # Both normal exit and timeout must terminate leftover descendants and prove Job empty before close.
            temp_db._reap_windows_job(job, proc.pid)
            job.close()
            job = None
            proc.wait(timeout=20)
        stdout = _decode_console(out_path.read_bytes())
        stderr = _decode_console(err_path.read_bytes())
        rc = proc.returncode
        if timed_out:
            stderr += "\nTEST_TIMEOUT_KILLED=1\n"
            if rc is None or rc == 0:
                rc = -9
        elif rc is None:
            rc = 1
        finished_cleanly = True
        _drop_forbidden_reasons.discard(run_key)
        return rc, stdout, stderr, timed_out
    finally:
        if job is not None:
            try:
                if job.active_pids():
                    job.terminate()
                job.close()
            except Exception:
                pass
        # If finished_cleanly is False (any exception above), run_key intentionally stays in _drop_forbidden_reasons.
        for tmp_file in (out_path, err_path):
            try:
                tmp_file.unlink(missing_ok=True)
            except OSError:
                pass
        shutil.rmtree(gate_dir, ignore_errors=True)


def run_backup(executable, script_path, backup_dir, args, timeout, env):
    """All full backup invocations (baseline/third/WhatIf) share the Job Object lifecycle executor."""
    rc, out_s, err_s, _ = run_injected(
        [executable, "-NoProfile", "-File", str(script_path), "-BackupDir", str(backup_dir), *args],
        timeout,
        env,
    )
    return SimpleNamespace(returncode=rc, stdout=out_s, stderr=err_s)


_psql_reap_done = set()


def stop_owned_psql(snapshot_pid, expected_exe, expected_creation_ticks):
    """Explicit OpenProcess kernel handle + GetProcessTimes ticks + image path check; default-deny DROP until receipt."""
    if not snapshot_pid or int(snapshot_pid) <= 0 or not expected_creation_ticks:
        _drop_forbidden_reasons.add(f"psql-identity-missing:{snapshot_pid}:{expected_creation_ticks}")
        raise RuntimeError(f"missing frozen psql identity for PID {snapshot_pid}; refuse to stop or DROP")
    reap_key = (int(snapshot_pid), int(expected_creation_ticks))
    if reap_key in _psql_reap_done:
        return
    psql_key = f"psql:{reap_key[0]}:{reap_key[1]}"
    _drop_forbidden_reasons.add(psql_key)
    expected_escaped = str(expected_exe).replace("'", "''")
    # OpenProcess handle binds the exact kernel process object: PID reuse after OpenProcess is impossible.
    # Ticks come from GetProcessTimes on that handle (same time source as freeze StartTime). Only explicit receipts clear psql_key.
    ps_cmd = (
        "$ErrorActionPreference='Stop'; "
        "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; using System.Text; "
        "public static class ProcGuard { "
        "[DllImport(\"kernel32.dll\", SetLastError=true)] public static extern IntPtr OpenProcess(uint a, bool b, int c); "
        "[DllImport(\"kernel32.dll\", SetLastError=true)] public static extern bool GetProcessTimes(IntPtr h, out long a, out long b, out long c, out long d); "
        "[DllImport(\"kernel32.dll\", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool QueryFullProcessImageNameW(IntPtr h, uint f, StringBuilder s, ref int n); "
        "[DllImport(\"kernel32.dll\")] public static extern uint WaitForSingleObject(IntPtr h, uint m); "
        "[DllImport(\"kernel32.dll\", SetLastError=true)] public static extern bool TerminateProcess(IntPtr h, uint c); "
        "[DllImport(\"kernel32.dll\")] public static extern bool CloseHandle(IntPtr h); }'; "
        f"$h = [ProcGuard]::OpenProcess(0x101001, $false, {reap_key[0]}); "
        "if ($h -eq [IntPtr]::Zero) { "
        "$err = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error(); "
        "if ($err -eq 87) { Write-Output 'OWNED_PSQL_ALREADY_EXITED'; exit 0 }; "
        "throw \"OpenProcess failed win32=$err\" }; "
        "try { "
        "$w0 = [ProcGuard]::WaitForSingleObject($h, 0); "
        "if ($w0 -eq 0) { Write-Output 'OWNED_PSQL_ALREADY_EXITED'; exit 0 }; "
        "if ($w0 -ne 258) { throw \"WaitForSingleObject(0) failed status=$w0\" }; "
        "[long]$tc = 0; [long]$te = 0; [long]$tk = 0; [long]$tu = 0; "
        "if (-not [ProcGuard]::GetProcessTimes($h, [ref]$tc, [ref]$te, [ref]$tk, [ref]$tu)) { "
        "$ge = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error(); throw \"GetProcessTimes failed win32=$ge\" }; "
        "$ticks = [DateTime]::FromFileTimeUtc($tc).Ticks; "
        f"if ($ticks -ne [int64]{reap_key[1]}) {{ Write-Output ('OWNED_PSQL_REFUSED_TICKS_MISMATCH ticks=' + $ticks); exit 0 }}; "
        "$sb = New-Object System.Text.StringBuilder 1024; [int]$sz = 1024; "
        "if (-not [ProcGuard]::QueryFullProcessImageNameW($h, 0, $sb, [ref]$sz)) { "
        "$qe = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error(); throw \"QueryFullProcessImageName failed win32=$qe\" }; "
        "$img = $sb.ToString(); "
        f"if ($img -ine '{expected_escaped}' -or [System.IO.Path]::GetFileName($img) -ine 'psql.exe') {{ "
        "throw \"owned psql image path mismatch despite matching creation ticks: $img\" }; "
        "if (-not [ProcGuard]::TerminateProcess($h, 1)) { "
        "if ([ProcGuard]::WaitForSingleObject($h, 0) -ne 0) { "
        "$te2 = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error(); throw \"TerminateProcess failed win32=$te2\" } }; "
        "if ([ProcGuard]::WaitForSingleObject($h, 5000) -ne 0) { throw 'owned psql still alive after TerminateProcess' }; "
        "Write-Output 'OWNED_PSQL_STOPPED' "
        "} finally { [void][ProcGuard]::CloseHandle($h) }"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
    except Exception as exc:
        raise RuntimeError(f"owned psql stop invocation unconfirmed for {psql_key}: {exc}") from exc
    if result.returncode == 0:
        lines = {line.strip() for line in result.stdout.splitlines() if line.strip()}
        stopped_ok = "OWNED_PSQL_STOPPED" in lines or "OWNED_PSQL_ALREADY_EXITED" in lines
        mismatch_ok = any(line.startswith("OWNED_PSQL_REFUSED_TICKS_MISMATCH") for line in lines)
        if stopped_ok or mismatch_ok:
            _drop_forbidden_reasons.discard(psql_key)
            _psql_reap_done.add(reap_key)
            print(result.stdout.strip(), flush=True)
            return
    raise RuntimeError(f"owned psql stop unconfirmed/failed: rc={result.returncode} out={result.stdout} err={result.stderr}")


valid_names = {row[0] for row in SCENARIOS}
requested = os.environ.get("BACKUP_SCENARIO", "")
if requested and requested not in valid_names:
    raise SystemExit(f"BACKUP_SCENARIO 非法：{requested!r}；可选 {sorted(valid_names)}")
selected = [row for row in SCENARIOS if not requested or row[0] == requested]
expected_runs = len(selected) * 2
executed_runs = 0

source_template = SOURCE.read_text(encoding="utf-8-sig")
assert "system_identifier='$systemIdentifier' AND host(inet_server_addr())='$serverAddress' AND inet_server_port()=$serverPort AND pid=$snapshotBackendPid" in source_template
assert "FROM pg_control_system() WHERE system_identifier='$systemIdentifier'" in source_template
pre_tamper_var = "$stagingPath" if "$stagingPath =" in source_template else "$finalPath"

for executable in ("pwsh", "powershell.exe"):
    for name, mock, extra_args, expected in selected:
        host_tag = executable.replace(".exe", "")
        injected = ROOT / f".reviews/0.21.0-round19-{name}-{host_tag}-{RUN_TAG}.ps1"
        backup_dir = Path(rf"C:\Work\backups\waste-recycling\r19-{name[:18]}-{RUN_TAG}-{host_tag}")
        keep = "2" if name in {"retention-finalpath-partial-trunc", "staged-kill-before-publish", "post-publish-pre-open-corrupt", "post-publish-quarantine-still-locked"} else "1"
        run_timeout = 15 if name == "timeout-fallback" else 90
        source = source_template.replace(
            "function Invoke-NativeProcessWithTimeout {",
            "function Invoke-NativeProcessWithTimeoutCore {",
            1,
        )
        source = source.replace("\n$originalPgPassword =", "\n[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n" + mock + "\n$originalPgPassword =", 1)
        snapshot_launch = "      -RedirectStandardOutput $snapshotOut -RedirectStandardError $snapshotErr -PassThru -WindowStyle Hidden\n"
        assert snapshot_launch in source
        source = source.replace(
            snapshot_launch,
            snapshot_launch
            + '  Write-Output "TEST_SNAPSHOT_PID=$($snapshotProcess.Id)"\n'
            + '  $null = $snapshotProcess.Handle\n'
            + '  Write-Output "TEST_PSQL_CREATION_TICKS=$($snapshotProcess.StartTime.ToUniversalTime().Ticks)"\n'
            + '  Write-Output "TEST_APPLICATION_NAME=$snapshotApplicationName"\n',
            1,
        )
        identity_marker = "  $snapshotId = $Matches[5]\n"
        assert identity_marker in source
        identity_injection = (
            identity_marker
            + '  Write-Output "TEST_BACKEND_PID=$snapshotBackendPid"\n'
            + '  Write-Output "TEST_SYSTEM_IDENTIFIER=$systemIdentifier"\n'
            + '  Write-Output "TEST_SERVER_ADDRESS=$serverAddress"\n'
            + '  Write-Output "TEST_SERVER_PORT=$serverPort"\n'
            + ("  Start-Sleep -Seconds 120\n" if name == "timeout-fallback" else "")
        )
        source = source.replace(identity_marker, identity_injection, 1)
        qlock_signal = backup_dir / "qlock-signal.txt"
        qlock_move = backup_dir / "qlock-move.txt"
        qlock_closed = backup_dir / "qlock-closed.txt"
        if name == "post-publish-quarantine-still-locked":
            wrapper_marker = "\n$originalPgPassword ="
            qlock_wrapper = (
                "\n$script:realMoveToQuarantine = ${function:Move-BackupToQuarantine}\n"
                "function Move-BackupToQuarantine([string]$TargetPath, [string]$SafeDb) {\n"
                "  $script:testBadLockStream = $null\n"
                "  try {\n"
                "    if ($env:TEST_QLOCK_SIGNAL) {\n"
                "      $script:testBadLockStream = [System.IO.File]::Open($TargetPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)\n"
                "      [System.IO.File]::WriteAllText($env:TEST_QLOCK_SIGNAL, $TargetPath, [System.Text.UTF8Encoding]::new($false))\n"
                "      $qlockDeadline = [DateTime]::UtcNow.AddSeconds(60)\n"
                "      while (-not (Test-Path -LiteralPath $env:TEST_QLOCK_MOVE)) {\n"
                "        if ([DateTime]::UtcNow -gt $qlockDeadline) { throw 'quarantine lock move signal timeout' }\n"
                "        Start-Sleep -Milliseconds 50\n"
                "      }\n"
                "    }\n"
                "    return (& $script:realMoveToQuarantine $TargetPath $SafeDb)\n"
                "  } finally {\n"
                "    if ($null -ne $script:testBadLockStream) { $script:testBadLockStream.Dispose(); $script:testBadLockStream = $null }\n"
                "    if ($env:TEST_QLOCK_CLOSED) { [System.IO.File]::WriteAllText($env:TEST_QLOCK_CLOSED, 'closed') }\n"
                "  }\n"
                "}\n"
            )
            assert wrapper_marker in source
            source = source.replace(wrapper_marker, qlock_wrapper + wrapper_marker, 1)
        if name == "snapshot-temp-delete-failure":
            cleanup_loop = "    foreach ($path in $snapshotTempFiles) {\n"
            assert cleanup_loop in source
            source = source.replace(
                cleanup_loop,
                "    $testSnapshotLock = [System.IO.File]::Open($snapshotOut, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)\n" + cleanup_loop,
                1,
            )
        if name == "retention-finalpath-invalid":
            retention_gate = "    $hasErrors ="
            assert retention_gate in source
            flip_byte = (
                f"    $testBytes = [System.IO.File]::ReadAllBytes({pre_tamper_var})\n"
                "    $testIdx = [Math]::Min(200, $testBytes.Length - 1)\n"
                "    $testBytes[$testIdx] = $testBytes[$testIdx] -bxor 0xFF\n"
                f"    [System.IO.File]::WriteAllBytes({pre_tamper_var}, $testBytes)\n"
            )
            source = source.replace(retention_gate, flip_byte + retention_gate, 1)
        elif name == "retention-finalpath-partial-trunc":
            retention_gate = "    $hasErrors ="
            source = source.replace(
                retention_gate,
                f"    $testTruncStream = [System.IO.File]::Open({pre_tamper_var}, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)\n"
                "    $testTruncStream.SetLength(64)\n"
                "    $testTruncStream.Close()\n" + retention_gate,
                1,
            )
        elif name == "post-publish-tamper-window":
            expired_anchor = "      $expired = @(\n"
            assert expired_anchor in source, "retention expiry anchor missing"
            pub_tamper = (
                "      $testPubBytes = [System.IO.File]::ReadAllBytes($finalPath)\n"
                "      $testPubIdx = [Math]::Min(200, $testPubBytes.Length - 1)\n"
                "      $testPubBytes[$testPubIdx] = $testPubBytes[$testPubIdx] -bxor 0xFF\n"
                "      try {\n"
                "        [System.IO.File]::WriteAllBytes($finalPath, $testPubBytes)\n"
                "        [Console]::Out.WriteLine('TEST_POST_PUBLISH_WRITE_SUCCEEDED=1')\n"
                "      } catch [System.IO.IOException] {\n"
                "        [Console]::Out.WriteLine('TEST_POST_PUBLISH_WRITE_BLOCKED=1')\n"
                "      }\n"
                "      [Console]::Out.Flush()\n"
            )
            source = source.replace(expired_anchor, pub_tamper + expired_anchor, 1)
        elif name in {"post-publish-pre-open-corrupt", "post-publish-quarantine-still-locked"}:
            move_anchor = "        Move-Item -LiteralPath $stagingPath -Destination $finalPath -ErrorAction Stop -WhatIf:$false\n"
            assert move_anchor in source, "publish move anchor missing"
            pre_open_tamper = (
                "        $testPreOpenBytes = [System.IO.File]::ReadAllBytes($finalPath)\n"
                "        $testPreOpenIdx = [Math]::Min(200, $testPreOpenBytes.Length - 1)\n"
                "        $testPreOpenBytes[$testPreOpenIdx] = $testPreOpenBytes[$testPreOpenIdx] -bxor 0xFF\n"
                "        [System.IO.File]::WriteAllBytes($finalPath, $testPreOpenBytes)\n"
                "        [Console]::Out.WriteLine('TEST_PRE_OPEN_TAMPER_INJECTED=1')\n"
                "        [Console]::Out.Flush()\n"
            )
            source = source.replace(move_anchor, move_anchor + pre_open_tamper, 1)
        elif name == "retention-delete-failure":
            retention_gate = "    $hasErrors ="
            lock_snippet = (
                "    $script:testExpiredLockStream = [System.IO.File]::Open('__LOCKED_EXPIRED_PATH__', [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::None)\n"
            )
            source = source.replace(retention_gate, lock_snippet + retention_gate, 1)
        elif name == "staged-kill-before-publish":
            retention_gate = "    $hasErrors ="
            source = source.replace(
                retention_gate,
                "    Write-Output \"TEST_STAGING_PATH=$stagingPath\"\n"
                "    [Console]::Out.WriteLine('TEST_STAGED_BEFORE_KILL=1')\n"
                "    [Console]::Out.Flush()\n"
                "    [System.Diagnostics.Process]::GetCurrentProcess().Kill()\n" + retention_gate,
                1,
            )
        injected.write_text(source, encoding="utf-8-sig")
        application_name = None
        backend_pid = None
        system_identifier = None
        snapshot_pid = None
        observer_engine = None
        previous_recovery = None
        previous_hash = None
        locked_expired_path = None
        locked_expired_hash = None
        tail_expired_path = None
        psql_creation_ticks = None
        pre_run_dumps = set()
        decoy_quarantine = None
        decoy_quarantine_hash = None
        quarantine_before = set()
        common_args = [*base_common_args, "-Keep", keep]
        per_run_temp = Path(tempfile.mkdtemp(prefix=f"backup-fault-temp-{RUN_TAG}-"))
        env = dict(os.environ)
        env["TEMP"] = str(per_run_temp)
        env["TMP"] = str(per_run_temp)
        if child_password is not None:
            env["PGPASSWORD"] = child_password
        timed_out = False
        try:
            if name in RETENTION_BASELINE_SCENARIOS:
                baseline = run_backup(executable, SOURCE, backup_dir, common_args, 90, env)
                assert baseline.returncode == 0, (name, executable, baseline.stdout, baseline.stderr)
                baseline_dumps = list(backup_dir.rglob("*.dump"))
                assert len(baseline_dumps) == 1, baseline_dumps
                previous_recovery = baseline_dumps[0]
                previous_hash = hashlib.sha256(previous_recovery.read_bytes()).hexdigest()
                decoy_quarantine = previous_recovery.with_name("sentinel-history-recovery.dump.quarantine")
                decoy_quarantine.write_bytes(b"previous-quarantine-evidence-must-survive")
                decoy_quarantine_hash = hashlib.sha256(decoy_quarantine.read_bytes()).hexdigest()
                if name == "retention-delete-failure":
                    # 显式时间序列（DESC 顺序：[previous_recovery, middle, tail]），锁定中间档：
                    # 既验证前档被删、后档在删中间档失败后仍被继续处理，又区分新发布档与被保留旧档。
                    archive_dir = previous_recovery.parent
                    middle = archive_dir / re.sub(r"\d{8}_\d{6}\.dump$", "20260101_000000.dump", previous_recovery.name)
                    tail = archive_dir / re.sub(r"\d{8}_\d{6}\.dump$", "20250101_000000.dump", previous_recovery.name)
                    now = time.time()
                    os.utime(previous_recovery, (now - 100, now - 100))
                    for path, ts in ((middle, now - 200), (tail, now - 300)):
                        path.write_bytes(previous_recovery.read_bytes())
                        os.utime(path, (ts, ts))
                    locked_expired_path = middle
                    locked_expired_hash = hashlib.sha256(middle.read_bytes()).hexdigest()
                    tail_expired_path = tail
                    assert "__LOCKED_EXPIRED_PATH__" in source
                    source = source.replace("__LOCKED_EXPIRED_PATH__", str(middle).replace("'", "''"), 1)
                    injected.write_text(source, encoding="utf-8-sig")
                pre_run_dumps = {p.resolve() for p in backup_dir.rglob("*.dump")}
                quarantine_before = {p.resolve() for p in backup_dir.rglob("*.quarantine")}
            run_env = env
            qlock_thread = None
            qlock_errors = []
            if name == "post-publish-quarantine-still-locked":
                import threading
                run_env = {
                    **env,
                    "TEST_QLOCK_SIGNAL": str(qlock_signal),
                    "TEST_QLOCK_MOVE": str(qlock_move),
                    "TEST_QLOCK_CLOSED": str(qlock_closed),
                }

                def _qlock_controller():
                    try:
                        deadline = time.monotonic() + 90
                        while not qlock_signal.exists():
                            if time.monotonic() > deadline:
                                raise RuntimeError("qlock signal not written within 90s")
                            time.sleep(0.05)
                        qlock_move.write_text("go", encoding="utf-8")
                        deadline = time.monotonic() + 90
                        while not qlock_closed.exists():
                            if time.monotonic() > deadline:
                                raise RuntimeError("qlock stream not closed within 90s")
                            time.sleep(0.05)
                    except BaseException as exc:
                        qlock_errors.append(exc)

                qlock_thread = threading.Thread(target=_qlock_controller, daemon=True)
                qlock_thread.start()
            rc, out_s, err_s, timed_out = run_injected(
                [executable, "-NoProfile", "-File", str(injected), "-BackupDir", str(backup_dir), *common_args, *extra_args],
                run_timeout,
                run_env,
            )
            if qlock_thread is not None:
                qlock_thread.join(95)
                assert not qlock_thread.is_alive() and not qlock_errors, ("qlock controller failed", qlock_errors)
            output = out_s + err_s
            # 超时和正常返回共用同一段身份提取与 observer 建立，任何断言失败都进入 finally 兜底。
            pid_match = re.search(r"TEST_SNAPSHOT_PID=(\d+)", out_s)
            app_match = re.search(r"TEST_APPLICATION_NAME=(waste-recycling-backup-[0-9a-f]+)", out_s)
            backend_match = re.search(r"TEST_BACKEND_PID=(\d+)", out_s)
            system_match = re.search(r"TEST_SYSTEM_IDENTIFIER=(\d+)", out_s)
            address_match = re.search(r"TEST_SERVER_ADDRESS=([0-9A-Fa-f:.]+)", out_s)
            port_match = re.search(r"TEST_SERVER_PORT=(\d+)", out_s)
            ticks_match = re.search(r"TEST_PSQL_CREATION_TICKS=(\d+)", out_s)
            if ticks_match:
                psql_creation_ticks = int(ticks_match.group(1))
            if app_match and backend_match and system_match and address_match and port_match:
                application_name = app_match.group(1)
                backend_pid = int(backend_match.group(1))
                system_identifier = system_match.group(1)
                server_address = address_match.group(1)
                server_port = int(port_match.group(1))
                observer_url = fault_base_url.difference_update_query(
                    ["hostaddr", "host", "port", "service", "dbname"]
                ).set(
                    host=server_address,
                    port=server_port,
                    database=fault_db_name,
                    username=str(fault_base_url.username),
                )
                observer_engine = create_engine(observer_url, connect_args={"connect_timeout": 10})
            snapshot_pid = int(pid_match.group(1)) if pid_match else None
            assert pid_match and app_match and backend_match and system_match and address_match and port_match and ticks_match, (name, out_s, err_s)
            snapshot_pid = int(pid_match.group(1))
            if name in {"timeout-fallback", "staged-kill-before-publish"}:
                # 父 PowerShell 被强杀/超时杀掉后，按 CIM 名称+路径+精确创建时间戳核验身份且仅回收一次。
                stop_owned_psql(snapshot_pid, Path(PG_BIN_DIR) / "psql.exe", psql_creation_ticks)
            if name == "post-decode-tamper-window":
                pre_m = re.search(r"TEST_PRE_TAMPER_SHA256=([0-9A-F]{64})", out_s)
                assert pre_m and previous_recovery is not None, (name, out_s, err_s)
                pre_tamper_sha = pre_m.group(1).upper()
                blocked = "TEST_TAMPER_WRITE_BLOCKED=1" in out_s
                succeeded = "TEST_TAMPER_WRITE_SUCCEEDED=1" in out_s
                assert blocked ^ succeeded and not timed_out, (name, blocked, succeeded, timed_out, out_s[-800:], err_s[-800:])
                formal_now = list(backup_dir.rglob("*.dump"))
                hashes_now = {hashlib.sha256(p.read_bytes()).hexdigest().upper() for p in formal_now}
                if blocked:
                    # 写句柄锁阻止了篡改：本轮备份必须正常成功并发布本轮新增的未篡改新档（不是旧档留存冒充）。
                    new_formal = {p.resolve() for p in formal_now} - pre_run_dumps
                    assert rc == 0 and len(formal_now) == 1 and len(new_formal) == 1 and hashes_now == {pre_tamper_sha}, (
                        "blocked tamper must still yield successful verified new archive",
                        rc, hashes_now, pre_tamper_sha, formal_now, out_s[-800:], err_s[-800:],
                    )
                else:
                    # 若写入未被锁拦截，必须由解码前后双哈希不一致拒绝，旧基准路径与内容哈希均不变且篡改档绝不进正式域。
                    assert (
                        rc != 0
                        and "解码前后文件长度或 SHA-256 不一致" in output
                        and set(formal_now) == {previous_recovery}
                        and hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash
                    ), (
                        "unblocked post-decode tamper must be rejected by double-hash check with baseline intact", out_s[-800:], err_s[-800:]
                    )
            elif name == "post-publish-tamper-window":
                assert not timed_out and rc == 0 and "TEST_POST_PUBLISH_WRITE_BLOCKED=1" in out_s and "TEST_POST_PUBLISH_WRITE_SUCCEEDED=1" not in out_s, (
                    "post-publish tamper must be blocked by held final archive handle and run must succeed with new valid archive",
                    rc, out_s[-800:], err_s[-800:],
                )
            elif name == "staged-kill-before-publish":
                assert "TEST_STAGED_BEFORE_KILL=1" in out_s and not timed_out, f"staged kill did not run at post-staging injection point: {out_s[-800:]}, {err_s[-800:]}"
                assert rc != 0
            else:
                assert not timed_out or name == "timeout-fallback", f"unexpected timeout for {name}: {out_s[-500:]}"
                assert rc != 0, f"{name} unexpectedly succeeded: {executable} OUT={out_s[-2000:]} ERR={err_s[-2000:]}"
                for marker in expected:
                    assert marker in output, (name, executable, marker, out_s, err_s)
            quarantine_after = {p.resolve() for p in backup_dir.rglob("*.quarantine")}
            new_quarantines = quarantine_after - quarantine_before
            if decoy_quarantine is not None:
                assert decoy_quarantine.exists(), "pre-existing quarantine file was deleted or overwritten"
                assert hashlib.sha256(decoy_quarantine.read_bytes()).hexdigest() == decoy_quarantine_hash
            if name in RETENTION_BASELINE_SCENARIOS:
                assert previous_recovery is not None and previous_hash is not None, f"scenario {name} baseline missing (must be in RETENTION_BASELINE_SCENARIOS)"
            if previous_recovery is not None:
                formal_dumps = list(backup_dir.rglob("*.dump"))
                if name in {"post-decode-tamper-window", "post-publish-tamper-window"}:
                    if name == "post-publish-tamper-window":
                        new_set = {p.resolve() for p in formal_dumps} - pre_run_dumps
                        assert len(new_set) == 1 and len(formal_dumps) == 1 and not previous_recovery.exists(), (
                            f"post-publish protected archive must be sole retained valid recovery: {formal_dumps}"
                        )
                        only_new = next(iter(new_set))
                        assert only_new.read_bytes()[:5] == b"PGDMP"
                        dec = subprocess.run([str(PG_RESTORE), "-f", "NUL", str(only_new)], capture_output=True, timeout=60)
                        assert dec.returncode == 0, dec.stderr
                    assert not new_quarantines
                elif name == "pre-freeze-corrupt":
                    assert not list(backup_dir.rglob("*.candidate")), "failed pre-freeze decode left .candidate staging files"
                    assert set(formal_dumps) == {previous_recovery}
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash
                elif name == "retention-postcheck-quarantine":
                    assert formal_dumps == [], f"corrupted post-retention archive left in formal namespace: {formal_dumps}"
                    assert len(new_quarantines) == 1 and all(
                        re.search(r"\.dump\.[0-9a-f]{32}\.quarantine$", q.name) and q != decoy_quarantine.resolve()
                        for q in new_quarantines
                    ), f"missing_guid_quarantine_evidence: new_quarantines={new_quarantines} (decoy must not satisfy)"
                elif name == "retention-delete-failure":
                    formal_resolved = {p.resolve() for p in formal_dumps}
                    new_archives = formal_resolved - pre_run_dumps
                    assert not previous_recovery.exists(), (
                        "retention_desc_before_locked_not_deleted: item before locked middle archive must be deleted"
                    )
                    assert tail_expired_path is not None and not tail_expired_path.exists(), (
                        "retention_loop_aborted_after_error: item after locked middle archive must still be deleted"
                    )
                    assert locked_expired_path is not None and locked_expired_path.exists(), (
                        "locked_expired_missing: locked expired archive must be retained"
                    )
                    assert hashlib.sha256(locked_expired_path.read_bytes()).hexdigest() == locked_expired_hash, (
                        "locked_expired_mutated"
                    )
                    assert len(new_archives) == 1 and all(p.read_bytes()[:5] == b"PGDMP" for p in new_archives), (
                        f"new_published_archive_missing_or_multiple: new={new_archives} formal={formal_resolved}"
                    )
                    new_archive = next(iter(new_archives))
                    decode_check = subprocess.run(
                        [str(PG_RESTORE), "-f", "NUL", str(new_archive)],
                        capture_output=True, timeout=60,
                    )
                    assert decode_check.returncode == 0, f"new archive failed pg_restore decode: {decode_check.stderr}"
                    assert formal_resolved == {new_archive, locked_expired_path.resolve()}, (
                        f"formal set mismatch after retention failure: {formal_resolved}"
                    )
                    assert new_quarantines == set(), f"unexpected quarantine files: {new_quarantines}"
                elif name == "post-publish-pre-open-corrupt":
                    assert "TEST_PRE_OPEN_TAMPER_INJECTED=1" in out_s and not timed_out and rc != 0, (out_s[-600:], err_s[-600:])
                    assert set(formal_dumps) == {previous_recovery}, (
                        f"pre-retention invalid published archive left in formal namespace: {formal_dumps}"
                    )
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash, (
                        "baseline A modified or deleted on pre-retention failure"
                    )
                    assert len(new_quarantines) == 1 and all(
                        re.search(r"\.dump\.[0-9a-f]{32}\.quarantine$", q.name) and q != decoy_quarantine.resolve()
                        for q in new_quarantines
                    ), f"corrupted pre-open archive must be quarantined: {new_quarantines}"
                    third = run_backup(executable, SOURCE, backup_dir, common_args, 90, env)
                    assert third.returncode == 0, (third.stdout, third.stderr)
                    formal_after_paths = {p.resolve() for p in backup_dir.rglob("*.dump")}
                    new_c_set = formal_after_paths - pre_run_dumps
                    assert len(formal_after_paths) == 2 and len(new_c_set) == 1 and previous_recovery.resolve() in formal_after_paths, (
                        f"Keep=2 next healthy run must retain baseline A and new C (bad B never occupies quota): {formal_after_paths}"
                    )
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash
                    c_new = next(iter(new_c_set))
                    dec_c = subprocess.run([str(PG_RESTORE), "-f", "NUL", str(c_new)], capture_output=True, timeout=60)
                    assert dec_c.returncode == 0, dec_c.stderr
                    assert all(q.exists() for q in new_quarantines), "quarantined bad archive must survive later healthy rotation"
                    print("post_publish_pre_open_quarantine_and_next_rotation=PASS", flush=True)
                elif name == "post-publish-quarantine-still-locked":
                    import ctypes
                    from ctypes import wintypes
                    assert "TEST_PRE_OPEN_TAMPER_INJECTED=1" in out_s, out_s[-800:]
                    assert rc != 0 and "final_artifact_invalid_before_retention" in output and not timed_out, (rc, out_s[-800:], err_s[-800:])
                    pending_markers = list(backup_dir.rglob("*.dump.quarantine-pending"))
                    assert len(pending_markers) == 1, f"quarantine-pending marker not persisted on failed quarantine: {pending_markers}"
                    formal_locked = {p.resolve() for p in backup_dir.rglob("*.dump")}
                    new_bad_set = formal_locked - pre_run_dumps
                    assert len(new_bad_set) == 1 and previous_recovery.resolve() in formal_locked and len(formal_locked) == 2, (
                        f"bad B must remain formal alongside untouched baseline A while quarantine locked: {formal_locked}"
                    )
                    assert len(new_quarantines) == 0, f"no quarantine evidence should exist while Move failed: {new_quarantines}"
                    bad_b = next(iter(new_bad_set))
                    assert bad_b.resolve() == Path(pending_markers[0].read_text(encoding="utf-8-sig").strip()).resolve()
                    # Run 2b with external FileShare.None ctypes handle held: reconciliation must refuse to evict history.
                    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
                    kernel32.CreateFileW.restype = wintypes.HANDLE
                    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                    kernel32.CloseHandle.restype = wintypes.BOOL
                    lock_handle = kernel32.CreateFileW(str(bad_b), 0x80000000 | 0x40000000, 0, None, 3, 0x80, None)
                    invalid_handle = ctypes.c_void_p(-1).value
                    if not lock_handle or lock_handle == invalid_handle:
                        raise ctypes.WinError(ctypes.get_last_error())
                    try:
                        second = run_backup(executable, SOURCE, backup_dir, common_args, 90, env)
                        assert second.returncode != 0 and "quarantine_pending_still_locked" in (second.stdout + second.stderr), (
                            second.returncode, second.stdout[-800:], second.stderr[-800:]
                        )
                        assert bad_b.exists() and previous_recovery.exists() and pending_markers[0].exists()
                        assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash, (
                            "locked pending quarantine must not evict or modify baseline A"
                        )
                    finally:
                        kernel32.CloseHandle(lock_handle)
                    # Run 3 after external lock release: reconciliation moves B to GUID quarantine, clears marker, keeps {A, D}.
                    third = run_backup(executable, SOURCE, backup_dir, common_args, 90, env)
                    assert third.returncode == 0, (third.stdout, third.stderr)
                    assert not pending_markers[0].exists(), "quarantine-pending marker not removed after successful isolation"
                    formal_final = {p.resolve() for p in backup_dir.rglob("*.dump")}
                    new_d_set = formal_final - pre_run_dumps
                    assert len(formal_final) == 2 and len(new_d_set) == 1 and previous_recovery.resolve() in formal_final, (
                        f"after lock release Keep=2 must retain A plus new D: {formal_final}"
                    )
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash
                    new_quar_final = {p.resolve() for p in backup_dir.rglob("*.quarantine")} - quarantine_before
                    assert len(new_quar_final) == 1 and next(iter(new_quar_final)) != decoy_quarantine.resolve()
                    quar_file = next(iter(new_quar_final))
                    assert re.search(r"\.dump\.[0-9a-f]{32}\.quarantine$", quar_file.name), quar_file.name
                    d_new = next(iter(new_d_set))
                    dec_d = subprocess.run([str(PG_RESTORE), "-f", "NUL", str(d_new)], capture_output=True, timeout=60)
                    assert dec_d.returncode == 0, dec_d.stderr
                    print("quarantine_pending_cross_run_lock_protection=PASS", flush=True)
                else:
                    assert set(formal_dumps) == {previous_recovery}, (
                        f"failed or killed run left an unverified archive in formal rotation: {formal_dumps}"
                    )
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash, "baseline recovery content changed"
                    assert not new_quarantines, f"unexpected new quarantine files: {new_quarantines}"
                if name == "staged-kill-before-publish":
                    sp_m = re.search(r"TEST_STAGING_PATH=(.+)", out_s)
                    assert sp_m, out_s
                    sp_path = Path(sp_m.group(1).strip())
                    assert sp_path.name.endswith(".candidate") and sp_path.exists() and sp_path.read_bytes()[:5] == b"PGDMP", sp_path
                    third = run_backup(executable, SOURCE, backup_dir, common_args, 90, env)
                    assert third.returncode == 0, (third.stdout, third.stderr)
                    formal_after = set(backup_dir.rglob("*.dump"))
                    assert len(formal_after) == 2 and previous_recovery in formal_after and previous_recovery.exists(), (
                        f"Keep=2 after killed candidate run must retain baseline A plus new C, got {formal_after}"
                    )
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash
                if name == "retention-finalpath-partial-trunc":
                    third = run_backup(executable, SOURCE, backup_dir, common_args, 90, env)
                    assert third.returncode == 0, (third.stdout, third.stderr)
                    formal_after = set(backup_dir.rglob("*.dump"))
                    assert len(formal_after) == 2 and previous_recovery in formal_after, (
                        f"Keep=2 third successful run must retain baseline plus new archive, got {formal_after}"
                    )
                    assert hashlib.sha256(previous_recovery.read_bytes()).hexdigest() == previous_hash
                print(f"formal_rotation_integrity_verified=True host={executable}", flush=True)
            task_list = subprocess.run(
                ["tasklist.exe", "/FI", f"IMAGENAME eq psql.exe", "/FI", f"PID eq {snapshot_pid}", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                check=True,
            ).stdout
            import csv as _csv
            import io as _io
            surviving_psql_rows = [
                row for row in _csv.reader(_io.StringIO(task_list))
                if len(row) >= 2 and row[0].strip('"').lower() == "psql.exe" and row[1].strip('"') == str(snapshot_pid)
            ]
            assert not surviving_psql_rows, f"local psql survived {name}: {snapshot_pid} rows={surviving_psql_rows}"
            script_leftovers = snapshot_rows(observer_engine, application_name, backend_pid, system_identifier, server_address, server_port)
            if name not in BACKEND_LEFTOVER_EXPECTED:
                assert not script_leftovers, (
                    f"scenario {name} must leave zero snapshot backends; refusing to let test fallback mask leak: {script_leftovers}"
                )
            print(
                f"{name}=PASS host={executable} local_psql_alive=False "
                f"script_backend_alive={bool(script_leftovers)} observer_instance_verified=True",
                flush=True,
            )
            executed_runs += 1
        finally:
            # 数据库后端兜底永远先于任何文件清理执行，文件异常不得阻断后端回收。
            cleanup_errors = []
            try:
                if snapshot_pid is not None:
                    stop_owned_psql(snapshot_pid, Path(PG_BIN_DIR) / "psql.exe", psql_creation_ticks)
            except BaseException as exc:
                cleanup_errors.append(f"local_psql_cleanup: {exc}")
            try:
                if observer_engine is not None and application_name is not None and backend_pid is not None:
                    leftovers = snapshot_rows(observer_engine, application_name, backend_pid, system_identifier, server_address, server_port)
                    if leftovers:
                        print(f"TEST_FALLBACK_CANCEL owned_backend={backend_pid}", flush=True)
                        cancel_owned_rows(observer_engine, leftovers, system_identifier, server_address, server_port)
                    confirm_backend_gone(observer_engine, application_name, backend_pid, system_identifier, server_address, server_port)
                    print(f"fallback_backend_gone=True owned_backend={backend_pid}", flush=True)
            except BaseException as exc:
                cleanup_errors.append(f"backend_cleanup: {exc}")
            try:
                if observer_engine is not None:
                    observer_engine.dispose()
            except Exception:
                pass
            for cleaner in (
                lambda: injected.unlink(missing_ok=True),
                lambda: shutil.rmtree(backup_dir, ignore_errors=True),
                lambda: shutil.rmtree(per_run_temp, ignore_errors=True),
            ):
                try:
                    cleaner()
                except BaseException as exc:
                    cleanup_errors.append(f"file_cleanup: {exc}")
            if cleanup_errors:
                raise RuntimeError(f"场景清理未全部完成：{cleanup_errors}")

assert executed_runs == expected_runs, f"executed_runs={executed_runs} expected={expected_runs}"
print(f"backup_fault_scenarios_executed={executed_runs} expected={expected_runs}=PASS")

if not requested:
    # 变异测试：移除 SHA-256 比较后，同长度中部翻字节场景必须失败（证明摘要比较本身有效）。
    hash_line = "  return ($Actual -ieq $Expected)"
    assert hash_line in source_template, "hash comparison anchor not found for mutation check"
    mutated = source_template.replace(hash_line, "    return $true", 1)
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", encoding="utf-8-sig", delete=False) as handle:
        handle.write(mutated)
        mutant_path = handle.name
    try:
        child_env = {
            **os.environ,
            "BACKUP_SCENARIO": "retention-finalpath-invalid",
            "BACKUP_SOURCE_OVERRIDE": mutant_path,
        }
        child = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())], env=child_env,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
        )
        combined = child.stdout + child.stderr
        assert "fault_temp_db_dropped=" in child.stdout and "FAULT_TEMP_DB_RETAINED_OR_DROP_FAILED" not in combined, (
            "mutant child must prove its fault temp DB dropped and not retained on failure", child.returncode, combined[-1500:]
        )
        assert child.returncode != 0 and "unexpectedly succeeded" in combined, (
            "SHA-256 mutant survived same-length corruption test or failed for wrong reason",
            child.returncode, combined[-1500:],
        )
        print("sha256_comparison_mutation_caught=PASS")
    finally:
        Path(mutant_path).unlink(missing_ok=True)

    # 变异测试：把隔离 Move-Item 换成直接删除坏档，隔离集合差断言必须抓红（诱饵不得满足）。
    move_quarantine = "Move-Item -LiteralPath $TargetPath -Destination $quarantinePath -ErrorAction Stop -WhatIf:$false"
    assert move_quarantine in source_template, "quarantine move anchor not found"
    mutated_quarantine = source_template.replace(
        move_quarantine,
        "Remove-Item -LiteralPath $TargetPath -Force -ErrorAction Stop -WhatIf:$false",
        1,
    )
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", encoding="utf-8-sig", delete=False) as handle:
        handle.write(mutated_quarantine)
        mutant_q_path = handle.name
    try:
        child = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            env={**os.environ, "BACKUP_SCENARIO": "retention-postcheck-quarantine", "BACKUP_SOURCE_OVERRIDE": mutant_q_path},
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
        )
        combined = child.stdout + child.stderr
        assert "fault_temp_db_dropped=" in child.stdout and "FAULT_TEMP_DB_RETAINED_OR_DROP_FAILED" not in combined, (
            "mutant child must prove its fault temp DB dropped and not retained on failure", child.returncode, combined[-1500:]
        )
        assert child.returncode != 0 and "missing_guid_quarantine_evidence" in combined, (
            "delete-instead-of-quarantine mutant survived or failed for wrong reason",
            child.returncode, combined[-1500:],
        )
        print("quarantine_evidence_mutation_caught=PASS")
    finally:
        Path(mutant_q_path).unlink(missing_ok=True)

    # 变异测试：删除遇错即中止循环，锁定中间档后方的 tail 残留断言必须抓红。
    catch_anchor = "                $retentionError = if ([string]::IsNullOrEmpty($retentionError)) { \"$($item.Name): $deleteItemError\" } else { \"$retentionError；$($item.Name): $deleteItemError\" }"
    assert catch_anchor in source_template, "per-item retention catch anchor not found"
    mutated_loop = source_template.replace(catch_anchor, "                $retentionError = \"abort-first-error\"; break", 1)
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", encoding="utf-8-sig", delete=False) as handle:
        handle.write(mutated_loop)
        mutant_loop_path = handle.name
    try:
        child = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            env={**os.environ, "BACKUP_SCENARIO": "retention-delete-failure", "BACKUP_SOURCE_OVERRIDE": mutant_loop_path},
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
        )
        combined = child.stdout + child.stderr
        assert "fault_temp_db_dropped=" in child.stdout and "FAULT_TEMP_DB_RETAINED_OR_DROP_FAILED" not in combined, (
            "mutant child must prove its fault temp DB dropped and not retained on failure", child.returncode, combined[-1500:]
        )
        assert child.returncode != 0 and "retention_loop_aborted_after_error" in combined, (
            "abort-on-first-error retention mutant survived or failed for wrong reason",
            child.returncode, combined[-1500:],
        )
        print("retention_loop_tolerance_mutation_caught=PASS")
    finally:
        Path(mutant_loop_path).unlink(missing_ok=True)

    # 变异测试：首检失败隔离 Move 失败但不写 .quarantine-pending 持久标记时，跨轮独占锁保护场景必须抓红。
    marker_write_anchor = "            Write-QuarantinePendingMarker -TargetPath $finalPath\n"
    assert marker_write_anchor in source_template, "quarantine-pending marker anchor not found"
    mutated_marker = source_template.replace(marker_write_anchor, "            $null = 'marker-suppressed'\n", 1)
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", encoding="utf-8-sig", delete=False) as handle:
        handle.write(mutated_marker)
        mutant_marker_path = handle.name
    try:
        child = subprocess.run(
            [sys.executable, str(Path(__file__).resolve())],
            env={**os.environ, "BACKUP_SCENARIO": "post-publish-quarantine-still-locked", "BACKUP_SOURCE_OVERRIDE": mutant_marker_path},
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
        )
        combined = child.stdout + child.stderr
        assert "fault_temp_db_dropped=" in child.stdout and "FAULT_TEMP_DB_RETAINED_OR_DROP_FAILED" not in combined, (
            "marker mutant child must drop its temp DB", child.returncode, combined[-1500:]
        )
        assert child.returncode != 0 and "quarantine-pending marker not persisted" in combined, (
            "marker-suppression mutant survived cross-run lock test or failed for wrong reason",
            child.returncode, combined[-1500:],
        )
        print("quarantine_pending_marker_mutation_caught=PASS")
    finally:
        Path(mutant_marker_path).unlink(missing_ok=True)

    # 正常 -WhatIf 预演在双宿主下必须退出码 0、日志说明预览完成、正式目录零 .dump 发布且不残留快照后端。
    for host in ("pwsh", "powershell.exe"):
        whatif_dir = Path(rf"C:\Work\backups\waste-recycling\round19-whatif-ok-{RUN_TAG}-{host.replace('.', '-')}")
        try:
            proc = run_backup(
                host, SOURCE, whatif_dir, [*base_common_args, "-Keep", "1", "-WhatIf"], 120,
                {**os.environ, "PGPASSWORD": child_password} if child_password else dict(os.environ),
            )
            text_out = proc.stdout + proc.stderr
            assert proc.returncode == 0 and "WhatIf" in text_out, (host, proc.returncode, text_out[-1500:])
            assert "WhatIf 预览完成" in text_out, (host, text_out[-1500:])
            assert list(whatif_dir.rglob("*.dump")) == [] and list(whatif_dir.rglob("*.candidate")) == [], whatif_dir
            print(f"whatif_dry_run_exit_zero=PASS host={host} formal_dumps=0", flush=True)
        finally:
            shutil.rmtree(whatif_dir, ignore_errors=True)

# 所有正常结束路径（含 BACKUP_SCENARIO 单场景）显式执行删库并验证成功，失败直接非零退出；
# 中途异常路径由已提前注册的 atexit 尽力清理，未确认进程树在场时拒绝 DROP 并保留现场。
_drop_fault_db()
print(f"fault_temp_db_dropped={fault_db_name}", flush=True)
