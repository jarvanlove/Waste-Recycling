"""Create/drop owned PostgreSQL databases for verify and pytest.

create prints <database-url>\n<random-owner-token>\n<created-database-oid>.
drop reads the three TEMP_DB_* values from the inherited environment. Creation,
normal cleanup and failed-setup cleanup all bind the original token and OID.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import hmac
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_ROOT = REPO_ROOT / "server"
sys.path.insert(0, str(SERVER_ROOT))

from app.config import get_settings  # noqa: E402

TEMP_DB_RE = re.compile(r"^waste_recycling_(verify|pytest)_[a-z0-9_]+$")
DB_OPTIONS = "-c statement_timeout=30000 -c lock_timeout=10000"
_WINDOWS_LAUNCH_GATE = """import subprocess
import sys
import time
from pathlib import Path

gate = Path(sys.argv[1])
deadline = time.monotonic() + 10
while not gate.exists():
    if time.monotonic() >= deadline:
        raise SystemExit(96)
    time.sleep(0.01)
raise SystemExit(subprocess.call(sys.argv[2:]))
"""


class ProcessTreeCleanupError(RuntimeError):
    """The child tree is not proven dead; the temporary database must be preserved."""


def _engine(database_url, **kwargs):
    return create_engine(
        database_url,
        connect_args={"connect_timeout": 10, "options": DB_OPTIONS},
        pool_timeout=10,
        hide_parameters=True,
        **kwargs,
    )


def _instance_identity(conn) -> tuple[str, str | None, int]:
    sid, address, port = conn.execute(
        text("SELECT system_identifier, host(inet_server_addr()), inet_server_port() FROM pg_control_system()")
    ).one()
    return str(sid), (str(address) if address is not None else None), int(port)


def _admin_url(base_url: str):
    return make_url(base_url).difference_update_query(["dbname"]).set(database="postgres")


def _lock_key(database_name: str) -> int:
    return int.from_bytes(hashlib.sha256(database_name.encode("utf-8")).digest()[:8], "big", signed=True)


@contextmanager
def _database_lock(admin_engine, database_name: str):
    """Serialize cooperating CREATE/DROP operations for one database name."""
    key = _lock_key(database_name)
    with admin_engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:key)"), {"key": key})
        try:
            yield conn
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})


class _WindowsJob:
    """Own a kill-on-close Job Object and query its live process list."""

    def __init__(self, process: subprocess.Popen):
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self._kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self._kernel32.SetInformationJobObject.restype = wintypes.BOOL
        self._kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        self._kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, ctypes.c_uint]
        self._kernel32.TerminateJobObject.restype = wintypes.BOOL
        self._kernel32.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
        ]
        self._kernel32.QueryInformationJobObject.restype = wintypes.BOOL
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32.CloseHandle.restype = wintypes.BOOL
        self.handle = self._kernel32.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self._set_kill_on_close()
            if not self._kernel32.AssignProcessToJobObject(self.handle, wintypes.HANDLE(process._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            try:
                self.close()
            except ProcessTreeCleanupError:
                pass
            raise

    def _check(self, result, action):
        if not result:
            error = ctypes.get_last_error()
            raise ProcessTreeCleanupError(f"Windows Job Object {action} 失败：{error}")
        return result

    def _set_kill_on_close(self):
        class BasicLimit(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
            )]

        class ExtendedLimit(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimit),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        info = ExtendedLimit()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        self._check(
            self._kernel32.SetInformationJobObject(
                self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)
            ),
            "SetInformationJobObject",
        )

    def active_pids(self) -> set[int]:
        class ProcessIdList(ctypes.Structure):
            _fields_ = [
                ("NumberOfAssignedProcesses", wintypes.DWORD),
                ("NumberOfProcessIdsInList", wintypes.DWORD),
                ("ProcessIdList", ctypes.c_size_t * 1024),
            ]

        info = ProcessIdList()
        returned = wintypes.DWORD()
        self._check(
            self._kernel32.QueryInformationJobObject(
                self.handle, 3, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(returned)
            ),
            "QueryInformationJobObject",
        )
        assigned = int(info.NumberOfAssignedProcesses)
        listed = int(info.NumberOfProcessIdsInList)
        if assigned != listed or listed > 1024:
            raise ProcessTreeCleanupError(f"Windows Job Object 活动 PID 列表不完整：assigned={assigned}, listed={listed}")
        return {int(info.ProcessIdList[index]) for index in range(listed)}

    def terminate(self):
        self._check(self._kernel32.TerminateJobObject(self.handle, 1), "TerminateJobObject")

    def close(self):
        if self.handle:
            handle = self.handle
            self.handle = None
            self._check(self._kernel32.CloseHandle(handle), "CloseHandle")


def _reap_windows_job(job: _WindowsJob, root_pid: int) -> bool:
    """Terminate any remaining job members and prove the job is empty."""
    remaining = job.active_pids()
    had_descendants = bool(remaining - {root_pid})
    if remaining:
        job.terminate()
    deadline = time.monotonic() + 10
    while remaining:
        if time.monotonic() >= deadline:
            raise ProcessTreeCleanupError(f"Windows Job Object 仍有活动进程：{sorted(remaining)}")
        time.sleep(0.05)
        remaining = job.active_pids()
    return had_descendants


def _read_output(handle) -> str:
    handle.seek(0)
    return handle.read().decode("utf-8", errors="replace")


def _run(command: list[str], database_url: str) -> None:
    env = os.environ.copy()
    # Migration/seed/process children never need the parent's database deletion capability.
    for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
        env.pop(key, None)
    env["DATABASE_URL"] = database_url
    env["ALEMBIC_CONFIG"] = str(SERVER_ROOT / "alembic.ini")
    env["PGCONNECT_TIMEOUT"] = "10"
    env["PGOPTIONS"] = DB_OPTIONS
    process_tree_proven = True
    try:
        # Files instead of PIPE: a surviving grandchild cannot keep communicate() waiting for EOF.
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file, tempfile.TemporaryDirectory(prefix="temp-db-launch-") as launch_directory:
            launch_command = command
            launch_gate = None
            if os.name == "nt":
                # A venv python.exe is a launcher that starts base Python before returning.
                # Isolate only the trusted gate; the business command keeps its normal environment.
                launch_gate = Path(launch_directory) / "assigned"
                gate_python = getattr(sys, "_base_executable", sys.executable)
                launch_command = [gate_python, "-I", "-S", "-c", _WINDOWS_LAUNCH_GATE, str(launch_gate), *command]
            # Popen() itself has an uncertain launch result; earlier file setup failures do not.
            if os.name == "nt":
                process_tree_proven = False
            process = subprocess.Popen(
                launch_command,
                cwd=SERVER_ROOT,
                env=env,
                stdout=stdout_file,
                stderr=stderr_file,
            )
            job = None
            interrupted = None
            returncode = None
            had_descendants = False
            try:
                if os.name == "nt":
                    try:
                        job = _WindowsJob(process)
                        launch_gate.touch()
                    except BaseException as exc:
                        try:
                            process.kill()
                            process.wait(timeout=10)
                        except BaseException:
                            pass
                        raise ProcessTreeCleanupError("无法把迁移子进程纳入 Windows Job Object") from exc
                try:
                    returncode = process.wait(timeout=120)
                except BaseException as exc:
                    interrupted = exc
                    if job is not None:
                        job.terminate()
                        process.wait(timeout=10)
                    else:
                        process.kill()
                        process.wait(timeout=10)
                if job is not None:
                    # Root exit is not tree exit: normal and exceptional returns both prove the Job is empty.
                    had_descendants = _reap_windows_job(job, process.pid)
            finally:
                if job is not None:
                    final_reap_proven = False
                    try:
                        _reap_windows_job(job, process.pid)
                        final_reap_proven = True
                    finally:
                        job.close()
                        # Only a successful final empty-job proof and close permits database cleanup.
                        if final_reap_proven:
                            process_tree_proven = True
            stdout = _read_output(stdout_file)
            stderr = _read_output(stderr_file)
    except BaseException as exc:
        # A later file/directory cleanup error or KeyboardInterrupt must not restore DROP permission.
        if not process_tree_proven:
            raise ProcessTreeCleanupError("子进程树未确认退出，禁止删除临时库") from exc
        raise
    if interrupted is not None:
        if isinstance(interrupted, subprocess.TimeoutExpired):
            raise RuntimeError(f"命令超时（120s）：{' '.join(command)}\n{stdout}\n{stderr}") from interrupted
        raise interrupted
    if had_descendants:
        raise RuntimeError(f"命令主进程退出时仍有后代，已全部回收：{' '.join(command)}\n{stdout}\n{stderr}")
    if returncode:
        raise RuntimeError(f"命令失败（{returncode}）：{' '.join(command)}\n{stdout}\n{stderr}")


def create_temp_db(prefix: str, *, base_url: str | None = None, seed: bool = True) -> str:
    if prefix not in {"verify", "pytest"}:
        raise ValueError("prefix 仅允许 verify 或 pytest")
    base = make_url(base_url or get_settings().database_url)
    db_name = f"waste_recycling_{prefix}_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    if not TEMP_DB_RE.fullmatch(db_name):
        raise ValueError(f"非法临时库名：{db_name}")
    owner_token = uuid.uuid4().hex
    temp_url = base.difference_update_query(["dbname"]).set(database=db_name)
    rendered_url = temp_url.render_as_string(hide_password=False)
    admin_engine = _engine(_admin_url(base.render_as_string(hide_password=False)), isolation_level="AUTOCOMMIT")
    engine = None
    owner_oid = None
    ownership_initialized = False
    ownership_commit_confirmed = False
    try:
        create_instance_key = None
        with _database_lock(admin_engine, db_name) as conn:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
            owner_oid = conn.execute(
                text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": db_name}
            ).scalar_one()
            # 在 CREATE DATABASE 所用的同一管理连接上冻结实例/端点身份，删除时必须匹配（防多主机路由同时漂移到克隆实例）。
            sid, address, port = _instance_identity(conn)
            create_instance_key = f"{sid}|{address}|{port}"
        engine = _engine(temp_url)
        with engine.begin() as conn:
            actual = conn.execute(text("SELECT current_database()")).scalar_one()
            if actual != db_name:
                raise RuntimeError(f"临时库身份不符：current_database()={actual}")
            conn.execute(
                text(
                    "CREATE TABLE _temp_db_ownership (token TEXT NOT NULL, database_oid BIGINT NOT NULL, "
                    "instance_key TEXT NOT NULL)"
                )
            )
            conn.execute(
                text("INSERT INTO _temp_db_ownership (token,database_oid,instance_key) VALUES (:token,:oid,:instance_key)"),
                {"token": owner_token, "oid": owner_oid, "instance_key": create_instance_key},
            )
            # INSERT succeeded: any later commit-result uncertainty must preserve the database.
            ownership_initialized = True
        ownership_commit_confirmed = True
        _run(
            [sys.executable, "-m", "alembic", "-c", str(SERVER_ROOT / "alembic.ini"), "upgrade", "head"],
            rendered_url,
        )
        if seed:
            _run([sys.executable, "scripts/seed_categories.py", "--with-demo-prices"], rendered_url)
        os.environ["TEMP_DB_URL"] = rendered_url
        os.environ["TEMP_DB_OWNER_TOKEN"] = owner_token
        os.environ["TEMP_DB_OWNER_OID"] = str(owner_oid)
        return rendered_url
    except BaseException as exc:
        if engine is not None:
            engine.dispose()
        if isinstance(exc, ProcessTreeCleanupError):
            raise RuntimeError(f"临时库 {db_name} 的子进程树未确认退出，数据库保留待人工核对") from exc
        if ownership_initialized and not ownership_commit_confirmed:
            raise RuntimeError(f"临时库 {db_name} 的所有权提交结果未确认，禁止清理，数据库保留待人工核对") from exc
        if owner_oid is not None:
            try:
                drop_temp_db(
                    rendered_url,
                    owner_token,
                    owner_oid,
                    _allow_uninitialized=not ownership_initialized,
                )
            except BaseException as cleanup_error:
                raise RuntimeError(
                    f"临时库 {db_name} 初始化失败，且所有权安全清理失败；数据库已保留待人工核对：{cleanup_error}"
                ) from exc
        raise
    finally:
        if engine is not None:
            engine.dispose()
        admin_engine.dispose()


def drop_temp_db(
    database_url: str,
    owner_token: str | None = None,
    owner_oid: int | str | None = None,
    *,
    _allow_uninitialized: bool = False,
    _require_no_other_backends: bool = False,
) -> str:
    url = make_url(database_url)
    db_name = url.database or ""
    if not TEMP_DB_RE.fullmatch(db_name):
        raise ValueError(f"拒绝删除非临时库：{db_name or '<empty>'}")
    expected_token = owner_token or os.environ.get("TEMP_DB_OWNER_TOKEN", "")
    raw_expected_oid = owner_oid if owner_oid is not None else os.environ.get("TEMP_DB_OWNER_OID", "")
    if not expected_token or raw_expected_oid == "":
        raise RuntimeError("缺少本轮临时库所有权令牌或创建时 OID，拒绝删除")
    try:
        expected_oid = int(raw_expected_oid)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("临时库创建时 OID 无效，拒绝删除") from exc

    candidate = _engine(url)
    admin_engine = _engine(_admin_url(database_url), isolation_level="AUTOCOMMIT")
    candidate_conn = None
    dropped = False
    transient_drop_sqlstates = {"42501", "55006", "55P03", "40P01"}
    try:
        # The advisory lock closes the old check-then-wait race with cooperating create/drop.
        with _database_lock(admin_engine, db_name) as admin_conn:
            # Non-superuser DROP ... FORCE can transiently hit a superuser background worker
            # (autovacuum/parallel/startup) racing on the fresh DB; retry only transient
            # SQLSTATEs with a full re-verification of OID/token/ownership/instance identity.
            for attempt in range(1, 6):
                current_oid = admin_conn.execute(
                    text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": db_name}
                ).scalar_one_or_none()
                if current_oid != expected_oid:
                    raise RuntimeError("临时库 OID 不符，拒绝删除")

                # Keep this connection open until DROP FORCE: the table lock prevents a
                # non-cooperating connection from changing ownership after our verification.
                candidate_conn = candidate.connect()
                actual_db, actual_oid = candidate_conn.execute(
                    text("SELECT current_database(),oid FROM pg_database WHERE datname=current_database()")
                ).one()
                if actual_db != db_name:
                    raise RuntimeError("临时库名称与实际连接不符，拒绝删除")
                if actual_oid != expected_oid:
                    raise RuntimeError("临时库 OID 不符，拒绝删除")
                ownership_exists = candidate_conn.execute(
                    text("SELECT to_regclass('_temp_db_ownership') IS NOT NULL")
                ).scalar_one()
                if ownership_exists:
                    candidate_conn.execute(text("LOCK TABLE _temp_db_ownership IN ACCESS EXCLUSIVE MODE"))
                ownership = candidate_conn.execute(
                    text("SELECT token,database_oid FROM _temp_db_ownership")
                ).one_or_none() if ownership_exists else None
                if ownership is None:
                    # Only the setup exception path may clean the gap before the ownership row exists.
                    if not _allow_uninitialized:
                        raise RuntimeError("临时库所有权表或记录缺失，拒绝删除")
                else:
                    actual_token, stored_oid = ownership
                    if not hmac.compare_digest(actual_token, expected_token):
                        raise RuntimeError("临时库所有权令牌不符，拒绝删除")
                    if stored_oid != expected_oid:
                        raise RuntimeError("临时库 OID 不符，拒绝删除")

                admin_identity = _instance_identity(admin_conn)
                target_identity = _instance_identity(candidate_conn)
                if admin_identity != target_identity or _instance_identity(admin_conn) != admin_identity:
                    raise RuntimeError(f"管理连接与目标库实例/端点不一致，拒绝跨实例删除：{admin_identity} != {target_identity}")
                if ownership is not None:
                    has_ikey_col = candidate_conn.execute(
                        text(
                            "SELECT count(*) FROM information_schema.columns "
                            "WHERE table_schema=current_schema() AND table_name='_temp_db_ownership' "
                            "AND column_name='instance_key'"
                        )
                    ).scalar_one()
                    if int(has_ikey_col):
                        stored_ikey = candidate_conn.execute(
                            text("SELECT instance_key FROM _temp_db_ownership")
                        ).scalar_one()
                        expected_ikey = f"{admin_identity[0]}|{admin_identity[1]}|{admin_identity[2]}"
                        if stored_ikey != expected_ikey:
                            raise RuntimeError(
                                f"临时库创建时实例身份不符，拒绝跨实例删除：{stored_ikey} != {expected_ikey}"
                            )
                current_oid = admin_conn.execute(
                    text("SELECT oid FROM pg_database WHERE datname=:name"), {"name": db_name}
                ).scalar_one_or_none()
                if current_oid != expected_oid:
                    raise RuntimeError("临时库 OID 已变化，拒绝删除")
                if _require_no_other_backends:
                    other_backends = candidate_conn.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname=current_database() AND pid<>pg_backend_pid()"
                        )
                    ).scalar_one()
                    if int(other_backends) != 0:
                        raise RuntimeError(f"临时库仍有 {other_backends} 个其他后端连接，拒绝 DROP")
                try:
                    # FORCE also closes candidate_conn; its ownership lock cannot be released
                    # to another writer before the database itself has been removed.
                    admin_conn.execute(text(f'DROP DATABASE "{db_name}" WITH (FORCE)'))
                    dropped = True
                    break
                except Exception as exc:
                    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None) or getattr(exc, "sqlstate", None)
                    if sqlstate not in transient_drop_sqlstates or attempt == 5:
                        raise
                    # FORCE may already have severed candidate_conn; discard its pool before retry.
                    try:
                        candidate_conn.close()
                    except Exception:
                        pass
                    candidate_conn = None
                    candidate.dispose()
                    time.sleep(0.3 * attempt)
    finally:
        if candidate_conn is not None:
            try:
                candidate_conn.close()
            except Exception:
                if not dropped:
                    raise
                # Expected forced disconnect after a successful DROP; nothing remains to roll back.
        candidate.dispose()
        admin_engine.dispose()
    return db_name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("--prefix", choices=["verify", "pytest"], required=True)
    create.add_argument("--no-seed", action="store_true")
    subparsers.add_parser("drop", help="Drop TEMP_DB_URL using its token and creation OID from the environment")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if args.command == "create":
        url = create_temp_db(args.prefix, seed=not args.no_seed)
        sys.stdout.write(
            url + "\n" + os.environ["TEMP_DB_OWNER_TOKEN"] + "\n" + os.environ["TEMP_DB_OWNER_OID"]
        )
    else:
        url = os.environ.get("TEMP_DB_URL")
        if not url:
            raise SystemExit("缺少 TEMP_DB_URL，拒绝删除")
        print(drop_temp_db(url), file=sys.stderr)


if __name__ == "__main__":
    main()
