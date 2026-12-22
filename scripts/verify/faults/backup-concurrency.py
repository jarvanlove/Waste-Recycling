"""Real cross-PowerShell backup serialization proof on an isolated temporary DB."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

if sys.flags.optimize:
    raise SystemExit("PYTHONOPTIMIZE 会删除故障验收断言，必须取消设置")

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/db"))
sys.path.insert(0, str(ROOT / "server"))
import temp_db
from sqlalchemy import create_engine, text

BACKUP_SCRIPT = ROOT / "scripts/db/backup-postgres.ps1"
RUN_TAG = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
BACKUP_ROOT = Path(os.environ.get("BACKUP_FAULT_ROOT", r"C:\Work\backups\waste-recycling")) / f"round16-concurrency-{RUN_TAG}"
JUNCTION_ROOT = BACKUP_ROOT.with_name(BACKUP_ROOT.name + "-junction")
PG_BIN_DIR = os.environ.get("PG_BIN_DIR", r"C:\Work\application\PostgreSQL\16\bin")
PG_RESTORE = Path(PG_BIN_DIR) / "pg_restore.exe"
# 首个外部子进程（mklink）启动前必须清除调用者带来的删库授权。
for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
    os.environ.pop(key, None)
WORK_DIR = None
url = None
junction_created = False
injected_b = None
injected_b_created = False
processes = []
release = threading.Event()
locked = threading.Event()
blocker_errors = []


def wait_for(predicate, seconds, label):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise RuntimeError(f"timeout: {label}")


def related_pids(database_name):
    """Find only processes whose command line names this run's unique temporary DB."""
    command = (
        "$ErrorActionPreference='Stop'; "
        "$rows=@(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { "
        "$_.ProcessId -ne $PID -and $_.CommandLine -and "
        f"$_.CommandLine.Contains('{database_name}')"
        " }); "
        "[Console]::Out.WriteLine('RELATED_QUERY_OK=' + $rows.Count); "
        "$rows | ForEach-Object { [Console]::Out.WriteLine($_.ProcessId) }"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=15, check=True,
    )
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    receipts = [line for line in lines if line.startswith("RELATED_QUERY_OK=")]
    if len(receipts) != 1:
        raise RuntimeError(f"related process query lacked one explicit receipt: {lines}")
    payload = lines[1:] if lines and lines[0] == receipts[0] else []
    if payload != [line for line in lines if line != receipts[0]]:
        raise RuntimeError(f"related process receipt was not the first non-empty line: {lines}")
    if receipts[0] != f"RELATED_QUERY_OK={len(payload)}":
        raise RuntimeError(f"related process query count did not match its PID payload: {lines}")
    if any(not re.fullmatch(r"[1-9]\d*", line) or int(line) > 0xFFFFFFFF for line in payload):
        raise RuntimeError(f"related process query returned a non-positive or invalid PID: {lines}")
    pids = [int(line) for line in payload]
    if len(set(pids)) != len(pids):
        raise RuntimeError(f"related process query returned duplicate PIDs: {lines}")
    return set(pids)


def descendant_pids(root_pids):
    command = (
        "$ErrorActionPreference='Stop'; "
        "Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId | ForEach-Object { "
        "[Console]::Out.WriteLine($_.ProcessId.ToString() + ':' + $_.ParentProcessId.ToString()) }"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=15, check=True,
    )
    children = {}
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        child_s, parent_s = line.split(":", 1)
        children.setdefault(int(parent_s), []).append(int(child_s))
    owned = set(root_pids)
    queue = list(root_pids)
    while queue:
        current = queue.pop()
        for child in children.get(current, []):
            if child not in owned:
                owned.add(child)
                queue.append(child)
    return owned


def stop_related_processes(database_name):
    # 只清理本轮 Popen 进程树的后代，绝不按命令行子串强杀外部无关进程。
    owned = descendant_pids({p.pid for p in processes}) | {p.pid for p in processes}
    related = related_pids(database_name)
    non_descendant = related - owned
    if non_descendant:
        print(f"TEST_RELATED_NON_DESCENDANT_PRESERVED pids={sorted(non_descendant)}", flush=True)
    targets = related & owned
    for pid in targets:
        print(f"TEST_FALLBACK_PROCESS_KILL pid={pid}", flush=True)
        subprocess.run(
            ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
            capture_output=True, timeout=15, check=True,
        )
    # 非本轮后代绝不强杀，但也不能残留未退出就 DROP；要求全部 related 进程消失，否则抛错拒绝 DROP。
    wait_for(lambda: not related_pids(database_name), 15, "all related processes naming this temp DB exit")


try:
    WORK_DIR = Path(tempfile.mkdtemp(prefix=f"backup-concurrency-{os.getpid()}-"))
    injected_b = WORK_DIR / "backup-B-lock.ps1"
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    initial_dumps = set(BACKUP_ROOT.rglob("*.dump"))
    if JUNCTION_ROOT.exists():
        raise RuntimeError(f"refusing to replace pre-existing junction path: {JUNCTION_ROOT}")
    subprocess.run(
        ["cmd.exe", "/c", "mklink", "/J", str(JUNCTION_ROOT), str(BACKUP_ROOT)],
        check=True,
        capture_output=True,
        text=True,
    )
    junction_created = True
    url = temp_db.create_temp_db("verify", seed=False)
    token = os.environ["TEMP_DB_OWNER_TOKEN"]
    oid = int(os.environ["TEMP_DB_OWNER_OID"])
    for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
        os.environ.pop(key, None)
    blocker_engine = create_engine(url, isolation_level="AUTOCOMMIT")

    def hold_schema_lock():
        conn = None
        try:
            conn = blocker_engine.connect()
            conn.exec_driver_sql("BEGIN")
            conn.exec_driver_sql("LOCK TABLE site_settings IN ACCESS EXCLUSIVE MODE")
            locked.set()
            if not release.wait(30):
                raise RuntimeError("lock release timeout")
            conn.exec_driver_sql("ROLLBACK")
        except BaseException as exc:
            blocker_errors.append(exc)
        finally:
            if conn is not None:
                try:
                    if conn.in_transaction():
                        conn.rollback()
                finally:
                    conn.close()

    blocker = threading.Thread(target=hold_schema_lock)
    blocker.start()
    if not locked.wait(10):
        raise RuntimeError("schema lock was not acquired before concurrent backup launch")
    frozen_url = temp_db.make_url(url)
    endpoint_engine = create_engine(url)
    try:
        with endpoint_engine.connect() as conn:
            ep_host, ep_port, ep_user = conn.execute(
                text("SELECT host(inet_server_addr()), inet_server_port(), current_user")
            ).one()
    finally:
        endpoint_engine.dispose()
    assert ep_host and ep_port and ep_user, (ep_host, ep_port, ep_user)
    common = [
        "-Database", frozen_url.database,
        "-DbHost", str(ep_host), "-Port", str(int(ep_port)), "-Username", str(ep_user),
        "-PgBinDir", PG_BIN_DIR,
        "-Keep", "1", "-DeploymentId", "round14-concurrent",
        "-EnvFile", str(ROOT / ".env"),
    ]
    child_env = dict(os.environ)
    if frozen_url.password:
        child_env["PGPASSWORD"] = str(frozen_url.password)
    source = BACKUP_SCRIPT.read_text(encoding="utf-8-sig")
    source = source.replace(
        "$ErrorActionPreference = 'Stop'\n",
        "$ErrorActionPreference = 'Stop'\nWrite-Output 'TEST_B_STARTED'\n",
        1,
    )
    lock_catch = "    } catch [System.IO.IOException] {\n"
    assert lock_catch in source
    source = source.replace(
        "function Enter-BackupLock([string]$Path) {\n",
        "function Enter-BackupLock([string]$Path) {\n  [Console]::Out.WriteLine(\"TEST_ENTER_LOCK=$Path\")\n  [Console]::Out.Flush()\n",
        1,
    )
    source = source.replace(
        "    $backupLock = Enter-BackupLock -Path $lockPath\n",
        "    Write-Output 'TEST_BEFORE_LOCK'\n    [Console]::Out.Flush()\n    $backupLock = Enter-BackupLock -Path $lockPath\n",
        1,
    )
    source = source.replace(
        "      throw \"psql 快照身份会话提前退出（代码 $($snapshotProcess.ExitCode)），已中止备份与清理\"\n",
        "      $earlyStderr = ((Read-SharedOutput $snapshotErr) -split \"\\r?\\n\") -join ' | '\n"
        "      throw \"psql 快照身份会话提前退出，已中止备份与清理；stderr=$earlyStderr\"\n",
        1,
    )
    injected_b.write_text(
        source.replace(
            lock_catch,
            lock_catch + "      [Console]::Out.WriteLine('TEST_LOCK_CONTENTION')\n      [Console]::Out.Flush()\n",
            1,
        ),
        encoding="utf-8-sig",
    )
    injected_b_created = True
    logs = []
    for name, executable, backup_root in (("A", "pwsh", BACKUP_ROOT), ("B", "powershell.exe", JUNCTION_ROOT)):
        script = BACKUP_SCRIPT if name == "A" else injected_b
        log_path = WORK_DIR / f"backup-{name}.log"
        log = log_path.open("wb")
        logs.append((log_path, log))
        if name == "B":
            time.sleep(0.5)
        process = subprocess.Popen([executable, "-NoProfile", "-File", str(script), "-BackupDir", str(backup_root), *common], stdout=log, stderr=subprocess.STDOUT, env=child_env)
        processes.append(process)
        if name == "A":
            wait_for(lambda: b".dump" in log_path.read_bytes(), 20, "first pg_dump start")
        else:
            wait_for(lambda: b"TEST_B_STARTED" in log_path.read_bytes(), 30, "second PowerShell startup")
            wait_for(lambda: b"TEST_BEFORE_LOCK" in log_path.read_bytes(), 15, "second backup lock entry")
            wait_for(lambda: b"TEST_LOCK_CONTENTION" in log_path.read_bytes(), 30, "second backup lock contention")

    # B has observably attempted the same exclusive lock; only now create the later marker.
    assert processes[1].poll() is None, "second backup exited after reporting lock contention"
    marker_engine = create_engine(url)
    try:
        with marker_engine.begin() as conn:
            conn.execute(text("CREATE TABLE round7_later_marker(id integer PRIMARY KEY)"))
            conn.execute(text("INSERT INTO round7_later_marker VALUES (1)"))
    finally:
        marker_engine.dispose()
    release.set()
    blocker.join(20)
    assert not blocker_errors, blocker_errors
    for process in processes:
        rc = process.wait(timeout=60)
        assert rc == 0, f"backup process failed: {rc}"
    dumps = [path for path in BACKUP_ROOT.rglob("*.dump") if path not in initial_dumps]
    assert len(dumps) == 1, f"Keep=1 expected one new archive for this database, got {dumps}"
    listing = subprocess.run([str(PG_RESTORE), "--list", str(dumps[0])], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "round7_later_marker" in listing, "retained archive is the older snapshot without the marker"
    print("concurrent_keep1=PASS")
    print("junction_uses_same_lock=True")
    print("second_process_lock_contention_observed=True")
    print("retained_has_later_marker=True")
    print("archive_count=1")

    # A future-dated historical archive must never displace the recovery point just published.
    archive_dir = dumps[0].parent
    future_path = archive_dir / re.sub(
        r"\d{8}_\d{6}(?:_\d+)?\.dump$", "20000101_000000.dump", dumps[0].name
    )
    future_path.write_bytes(dumps[0].read_bytes())
    future_time = time.time() + 86400
    os.utime(future_path, (future_time, future_time))
    archive_prefix = re.sub(r"\d{8}_\d{6}(?:_\d+)?\.dump$", "", dumps[0].name)
    before_retention = set(archive_dir.glob(f"{archive_prefix}*.dump"))
    retention_proc = subprocess.Popen(
        [
            "pwsh", "-NoProfile", "-File", str(BACKUP_SCRIPT),
            "-BackupDir", str(BACKUP_ROOT), *common,
        ],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=child_env,
    )
    processes.append(retention_proc)
    try:
        out_b, err_b = retention_proc.communicate(timeout=90)
    except subprocess.TimeoutExpired:
        # 留给 finally 的统一进程树回收处理，避免 Popen 未归属导致直接 DROP。
        raise RuntimeError("third retention backup timed out") from None
    retention_rc = retention_proc.returncode
    retention_out = (out_b or b"").decode("utf-8", errors="replace") + (err_b or b"").decode("utf-8", errors="replace")
    assert retention_rc == 0, retention_out
    after_retention = set(archive_dir.glob(f"{archive_prefix}*.dump"))
    new_archives = after_retention - before_retention
    assert len(new_archives) == 1, f"cannot identify this run's archive: {new_archives}"
    new_final = next(iter(new_archives))
    assert after_retention == {new_final}, (
        f"Keep=1 must retain only this run, final={new_final}, actual={after_retention}"
    )
    assert not future_path.exists(), "future-dated historical archive was not expired"
    subprocess.run([str(PG_RESTORE), "--list", str(new_final)], capture_output=True, check=True)
    print(f"future_timestamp_keep1=PASS current_archive_preserved={new_final.name}")
finally:
    release.set()
    for process in processes:
        if process.poll() is None:
            try:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True, timeout=15, check=False,
                )
            except Exception:
                pass
            try:
                process.wait(timeout=10)
            except Exception:
                pass
        if process.poll() is None:
            try:
                process.kill()
                process.wait(timeout=10)
            except Exception:
                pass
    for _, log in locals().get("logs", []):
        log.close()
    if injected_b_created and injected_b is not None:
        injected_b.unlink(missing_ok=True)
    if "blocker" in locals():
        blocker.join(20)
        assert not blocker.is_alive(), "schema blocker did not exit before temp DB cleanup"
    if "blocker_engine" in locals():
        blocker_engine.dispose()
    if url:
        # 根进程自身必须已退出（不依赖 CIM CommandLine 可见性），否则绝不 DROP。
        still_running_roots = [p.pid for p in processes if p.poll() is None]
        if still_running_roots:
            raise RuntimeError(f"registered backup root processes still alive; refusing temp DB drop: {still_running_roots}")
        # No temp DB DROP until every PowerShell/pg_dump/psql command tied to it has exited.
        database_name = temp_db.make_url(url).database
        stop_related_processes(database_name)
        cleanup_engine = create_engine(url, isolation_level="AUTOCOMMIT")
        try:
            # 不在所有权核验前 pg_cancel_backend 目标库其他会话（防同名库/路由漂移误取消无关会话查询）：
            # 仅等待本脚本自有进程退出后的后端自然消失，仍有残留则保留现场不 DROP。
            def owned_backends_gone():
                with cleanup_engine.connect() as check:
                    return check.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname=current_database() AND pid<>pg_backend_pid()"
                        )
                    ).scalar_one() == 0

            wait_for(owned_backends_gone, 15, "all other test database backend disappearance")
        finally:
            cleanup_engine.dispose()
        print("related_processes_exited_before_temp_db_drop=True", flush=True)
        temp_db.drop_temp_db(url, token, oid, _require_no_other_backends=True)
    if junction_created:
        os.rmdir(JUNCTION_ROOT)
    if WORK_DIR is not None:
        shutil.rmtree(WORK_DIR, ignore_errors=True)
    # 清理测试专用备份目录（仅删本 RUN_TAG 目录，不影响其他备份）。
    shutil.rmtree(BACKUP_ROOT, ignore_errors=True)
