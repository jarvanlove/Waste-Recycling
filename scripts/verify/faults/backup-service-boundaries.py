"""Round 12 red/green checks for service root exit and backup safety ordering."""
from pathlib import Path
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

if sys.flags.optimize:
    raise SystemExit("PYTHONOPTIMIZE 会删除故障验收断言，必须取消设置")

ROOT = Path(__file__).resolve().parents[3]
PG_BIN_DIR = os.environ.get("PG_BIN_DIR", r"C:\Work\application\PostgreSQL\16\bin")
bash = shutil.which("bash")
assert bash
source = (ROOT / "scripts/verify-orders.sh").read_text(encoding="utf-8")
stop_pid = source.split("stop_pid() {", 1)[1].split("\nservice_probe() {", 1)[0]
script = f"""
stop_pid() {{{stop_pid}
stop_pid 99999999
"""
result = subprocess.run([bash, "-c", script], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
assert result.returncode != 0, "an already-dead service root must not prove its descendants exited"
print("verify_dead_service_root_blocks_drop=PASS")

for spoofed_os in ("Windows_NT", "not-windows"):
    script = f"""
stop_pid() {{{stop_pid}
sleep 30 &
child=$!
PATH=/usr/bin
OS={spoofed_os}
stop_pid "$child"
rc=$?
kill "$child" 2>/dev/null || true
wait "$child" 2>/dev/null || true
exit "$rc"
"""
    result = subprocess.run([bash, "-c", script], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    assert result.returncode != 0 and "windows_process_tree_unavailable" in result.stderr, (spoofed_os, result.stdout, result.stderr)
print("verify_windows_tree_capability_fail_closed=PASS")

for fake_rc, fake_out in ((0, ""), (0, "UNKNOWN"), (0, "Windows_NT"), (0, "Linux"), (0, "Darwin"), (1, "Linux")):
    script = f"""
stop_pid() {{{stop_pid}
uname() {{ printf '%s\\n' {shlex.quote(fake_out)}; return {fake_rc}; }}
sleep 30 &
child=$!
stop_pid "$child"
rc=$?
kill "$child" 2>/dev/null || true
wait "$child" 2>/dev/null || true
exit "$rc"
"""
    result = subprocess.run([bash, "-c", script], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    assert result.returncode != 0 and "platform_unrecognized" in result.stderr, (fake_rc, fake_out, result.stdout, result.stderr)
print("verify_unknown_or_failed_uname_fail_closed=PASS")

backup = (ROOT / "scripts/db/backup-postgres.ps1").read_text(encoding="utf-8-sig")
for malicious in ("postgresql://127.0.0.1:1/waste_recycling", "-s"):
    result = subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "scripts/db/backup-postgres.ps1"),
            "-BackupDir", r"C:\Work\backups\waste-recycling\round12-invalid-input",
            "-Database", malicious, "-DbHost", "127.0.0.1", "-Port", "5432",
            "-Username", "waste", "-PgBinDir", PG_BIN_DIR,
            "-DeploymentId", "invalid-input", "-EnvFile", str(ROOT / ".env"), "-WhatIf",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0 and "invalid_database_name" in output, output
print("backup_connection_string_and_option_database_rejected=PASS")

dump_args = backup.split("$dumpArgs = @(", 1)[1].split("\n      )", 1)[0]
assert "--dbname=" in dump_args, "pg_dump database must be bound to an explicit option"
print("backup_pg_dump_explicit_dbname=PASS")

expired = backup.index("$expired = @(")
cleanup_verified = backup.index("      if (-not [string]::IsNullOrEmpty($serverCleanupError)")
snapshot_files_done = backup.index("    foreach ($name in $isolatedEnvNames)")
lock_disposed = backup.index("    if ($null -ne $backupLock)")
assert expired > cleanup_verified and expired > snapshot_files_done, "retention ran before snapshot cleanup proof"
assert expired < lock_disposed, "retention must run while the backup lock is still held"
print("backup_retention_after_cleanup_under_lock=PASS")

assert "Get-FileHash" in backup and "Test-VerifiedDumpArtifact" in backup, "retention verification must bind full length and SHA-256"
decode_idx = backup.index("-FilePath $pgRestore")
pre_hash_idx = backup.index("$finalSha256 = Get-OpenStreamSha256 -Stream $hashStream")
freeze_idx = backup.index("$finalLength = $hashStream.Length")
post_hash_idx = backup.index("$postDecodeSha256 = Get-OpenStreamSha256 -Stream $hashStream")
mismatch_idx = backup.index("解码前后文件长度或 SHA-256 不一致")
stream_open = backup[backup.rindex("$hashStream =", 0, freeze_idx):freeze_idx]
assert "FileShare]::Read)" in stream_open, "candidate hash stream must deny write/delete sharing across decode window"
assert pre_hash_idx < decode_idx and freeze_idx < decode_idx and decode_idx < post_hash_idx < mismatch_idx, (
    "immutable handle must hash before decode, decode with write lock held, then re-hash after decode and compare"
)
pgopts_anchor = "$env:PGOPTIONS = '-c statement_timeout=3600000"
pgopts_idx = backup.index(pgopts_anchor)
pgopts = backup[pgopts_idx:pgopts_idx + 200]
m_stmt = re.search(r"statement_timeout=(\d+)", pgopts)
m_idle = re.search(r"idle_in_transaction_session_timeout=(\d+)", pgopts)
assert m_stmt and m_idle and int(m_stmt.group(1)) >= 3600000 and int(m_idle.group(1)) >= 3600000, (
    "snapshot server statement_timeout and idle_in_transaction_session_timeout must exceed pg_dump(900s)+pg_restore(900s)+margin", pgopts
)
print("backup_snapshot_timeout_budget_covers_dump_and_decode=PASS")

staged_move = backup.index(".candidate")
expired = backup.index("$expired = @(")
after_retention = backup.index("final_artifact_invalid_after_retention")
staging_cleanup_idx = backup.index("$stagingCleanupError = $null")
assert staged_move < expired < after_retention < lock_disposed and staging_cleanup_idx < lock_disposed, (
    "candidate must stay outside .dump until checks pass, expiry/post-check/staging cleanup run under lock before Dispose"
)
final_stream_open_idx = backup.index("$finalStream = [System.IO.File]::Open($finalPath")
pre_ret_mismatch_idx = backup.index("发布后历史删除前正式档长度或 SHA-256 不符")
pre_ret_dispose_idx = backup.index("$finalStream.Dispose()", final_stream_open_idx)
pre_quarantine_idx = backup.index("$preQuarantinePath = Move-BackupToQuarantine -TargetPath $finalPath -SafeDb $safeDb")
pre_ret_catch_throw = backup.index("final_artifact_invalid_before_retention：发布后历史删除前正式档校验未通过")
post_ret_dispose_idx = backup.index("$finalStream.Dispose()", expired)
post_quarantine_idx = backup.index("$quarantinePath = Move-BackupToQuarantine", expired)
finally_open_idx = backup.index("} finally {\n      if ($null -ne $finalStream)")
final_stream_finally_dispose = backup.index("$finalStream.Dispose()", finally_open_idx)
assert (
    final_stream_open_idx < pre_ret_mismatch_idx < pre_ret_dispose_idx < pre_quarantine_idx
    < pre_ret_catch_throw < expired < post_ret_dispose_idx < post_quarantine_idx < after_retention
    < final_stream_finally_dispose < lock_disposed
), (
    "final archive must be verified before history deletion; failed pre-retention check quarantines bad new file without touching old ones; handle disposed before each quarantine move"
)
assert backup.count("Move-BackupToQuarantine -TargetPath $finalPath -SafeDb $safeDb") == 2, "both pre-retention and post-retention failures must quarantine bad new archive via shared non-overwrite helper"
assert "if (-not $dryRun)" in backup and "WhatIf 预览完成" in backup, "dry-run must skip publish/retention and finish cleanly"
quarantine_block = backup[backup.index("$postRetLength = $finalStream.Length"):lock_disposed]
assert "Move-Item -LiteralPath $finalPath -Destination $quarantinePath -Force" not in quarantine_block, "quarantine must never overwrite prior evidence with -Force"
print("backup_staging_publish_and_post_retention_order=PASS")

# 平台与进程树回收能力预检：必须在创建临时库/启动服务之前通过，且对未知平台或缺工具 fail-closed。
norm_source = source.replace("\r\n", "\n")
assert "\ncheck_tree_capability\nCREATE_OUTPUT=" in norm_source, "platform capability preflight must run immediately before temp DB creation"

def verify_preflight_order(text):
    assert "\ncheck_tree_capability\nCREATE_OUTPUT=" in text

try:
    verify_preflight_order(norm_source.replace("\ncheck_tree_capability\nCREATE_OUTPUT=", "\nCREATE_OUTPUT="))
except AssertionError:
    pass
else:
    raise AssertionError("preflight order negative control failed")

cap_fn = "check_tree_capability() {" + norm_source.split("check_tree_capability() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
for fake_uname_body, want_rc_zero in (("printf 'MINGW64_NT-10.0\\n'; return 0", True), ("printf 'Linux\\n'; return 0", False), ("return 1", False)):
    probe = f"""
{cap_fn}
uname() {{ {fake_uname_body}; }}
check_tree_capability
"""
    res = subprocess.run([bash, "-c", probe], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    if want_rc_zero:
        assert res.returncode == 0, (res.stdout, res.stderr)
    else:
        assert res.returncode != 0 and "platform_unrecognized" in res.stderr, (res.stdout, res.stderr)

for missing_tool in ("taskkill", "powershell.exe"):
    probe = f"""
{cap_fn}
uname() {{ printf 'MINGW64_NT-10.0\\n'; }}
command() {{ if [ "$2" = "{missing_tool}" ]; then return 1; fi; builtin command "$@"; }}
check_tree_capability
"""
    res = subprocess.run([bash, "-c", probe], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    assert res.returncode != 0 and "windows_process_tree_unavailable" in res.stderr, (missing_tool, res.stdout, res.stderr)

for broken_kind in ("missing_ps", "missing_timeout", "ps_W_fails", "windows_timeout_exe"):
    overrides = {
        "missing_ps": 'command() { if [ "$2" = "ps" ]; then return 1; fi; builtin command "$@"; }',
        "missing_timeout": 'command() { if [ "$2" = "timeout" ]; then return 1; fi; builtin command "$@"; }',
        "ps_W_fails": 'ps() { return 1; }',
        "windows_timeout_exe": 'timeout() { return 1; }',
    }[broken_kind]
    probe = f"""
{cap_fn}
uname() {{ printf 'MINGW64_NT-10.0\\n'; }}
{overrides}
check_tree_capability
"""
    res = subprocess.run([bash, "-c", probe], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    assert res.returncode != 0 and "windows_process_tree_unavailable" in res.stderr, (broken_kind, res.stdout, res.stderr)
for broken_row_kind, ps_override in (
    ("ps_row_wrong_pid", 'ps() { if [ "$1" = "-W" ] && [ "${2:-}" = "-p" ]; then printf "      PID    PPID    PGID     WINPID   TTY         UID    STIME COMMAND\n   999999      1   999999      42424  ?        197609 00:00:00 /usr/bin/bash\n"; return 0; fi; command ps "$@"; }'),
    ("ps_row_multiple", 'ps() { if [ "$1" = "-W" ] && [ "${2:-}" = "-p" ]; then printf "      PID    PPID    PGID     WINPID   TTY         UID    STIME COMMAND\n   %s      1      1      42424  ?        197609 00:00:00 /usr/bin/bash\n   %s      1      1      42425  ?        197609 00:00:00 /usr/bin/bash\n" "$$" "$$"; return 0; fi; command ps "$@"; }'),
    ("ps_row_nonzero_after_output", 'ps() { if [ "$1" = "-W" ] && [ "${2:-}" = "-p" ]; then printf "      PID    PPID    PGID     WINPID   TTY         UID    STIME COMMAND\n   %s      1      1      42424  ?        197609 00:00:00 /usr/bin/bash\n" "$$"; return 1; fi; command ps "$@"; }'),
):
    probe = f"""
{cap_fn}
uname() {{ printf 'MINGW64_NT-10.0\n'; }}
{ps_override}
check_tree_capability
"""
    res = subprocess.run([bash, "-c", probe], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    assert res.returncode != 0 and "windows_process_tree_unavailable" in res.stderr, (broken_row_kind, res.stdout, res.stderr)
print("verify_preflight_ps_and_gnu_timeout_capabilities=PASS")

# stop_pid must verify ps exit code and first-column MSYS PID match before taskkill, and use timeout --kill-after.
def run_stop_pid_probe(ps_override, body):
    with tempfile.TemporaryDirectory(prefix="stop-pid-counter-") as td:
        counter_file = Path(td) / "timeout-calls.txt"
        env = dict(os.environ, COUNTER_FILE=str(counter_file).replace("\\", "/"))
        script = f"""
{body}
sleep 30 &
child=$!
sleep() {{ :; }}
{ps_override}
timeout() {{ printf 'called\n' >> "$COUNTER_FILE"; kill -9 "$child" 2>/dev/null || true; return 0; }}
taskkill() {{ printf 'called\n' >> "$COUNTER_FILE"; kill -9 "$child" 2>/dev/null || true; return 0; }}
uname() {{ printf 'MINGW64_NT\n'; }}
stop_pid "$child"
rc=$?
kill "$child" 2>/dev/null || true
wait "$child" 2>/dev/null || true
echo "STOP_RC=$rc" >&2
exit 0
"""
        result = subprocess.run([bash, "-c", script], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
        count = len(counter_file.read_text(encoding="utf-8").splitlines()) if counter_file.exists() else 0
        return result, count


stop_body = f"stop_pid() {{{stop_pid}"
hdr = "      PID    PPID    PGID     WINPID   TTY         UID    STIME COMMAND"
for stop_kind, ps_override in (
    ("wrong_row_pid", f'ps() {{ printf "{hdr}\\n   999999      1   999999      54321  ?        197609 00:00:00 other.exe\\n"; return 0; }}'),
    ("ps_nonzero", f'ps() {{ printf "{hdr}\\n"; return 1; }}'),
    ("ps_extra_row", f'ps() {{ printf "{hdr}\\n   %s      1      1      54321  ?        197609 00:00:00 bash\\n   %s      1      1      54322  ?        197609 00:00:00 bash\\n" "$child" "$child"; return 0; }}'),
    ("wrong_winpid_header", f'ps() {{ printf "      PID    PPID    PGID     WINSID   TTY         UID    STIME COMMAND\\n   %s      1      1      54321  ?        197609 00:00:00 bash\\n" "$child"; return 0; }}'),
    ("zero_winpid", f'ps() {{ printf "{hdr}\\n   %s      1      1           0  ?        197609 00:00:00 bash\\n" "$child"; return 0; }}'),
):
    result, kill_calls = run_stop_pid_probe(ps_override, stop_body)
    assert kill_calls == 0 and "STOP_RC=0" not in result.stderr, (stop_kind, kill_calls, result.stdout, result.stderr)

# Mutation negative control: removing row-binding guards MUST let bad row reach timeout/taskkill (proves sentinel non-vacuous).
mutated_stop = stop_body.replace('if ($1 != want || $4 !~ /^[0-9]+$/ || $4+0 <= 0) bad = 1;', 'bad = 0;').replace('if ($1 != "PID" || $4 != "WINPID") bad = 1;', 'bad = 0;')
assert mutated_stop != stop_body, "stop_pid mutation anchor missing"
mut_result, mut_calls = run_stop_pid_probe(
    f'ps() {{ printf "{hdr}\\n   999999      1   999999      54321  ?        197609 00:00:00 other.exe\\n"; return 0; }}',
    mutated_stop,
)
assert mut_calls > 0 and "STOP_RC=0" in mut_result.stderr, ("mutation_should_kill", mut_calls, mut_result.stderr)
# Verify stop_pid taskkill invocations carry --kill-after matching preflight hard timeout.
stop_calls = re.findall(r"timeout[^\n]*taskkill", stop_pid)
assert len(stop_calls) >= 1 and all("--kill-after=" in call for call in stop_calls), stop_calls
print("verify_stop_pid_row_binding_and_hard_timeout=PASS")
print("verify_platform_capability_preflight_before_tempdb_and_fail_closed=PASS")
