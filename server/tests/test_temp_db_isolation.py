"""0.21.0：测试数据库必须为一次性隔离库，开发库删除护栏不可绕过。"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
import temp_db
from temp_db import drop_temp_db

from app.database import engine


def _restore_ownership_removed_by_test(database_url, owner_token, owner_oid):
    """Restore only a table this test removed; never overwrite unknown ownership."""
    db_name = make_url(database_url).database or ""
    admin_engine = temp_db._engine(temp_db._admin_url(database_url), isolation_level="AUTOCOMMIT")
    candidate = temp_db._engine(database_url)
    try:
        with temp_db._database_lock(admin_engine, db_name):
            with candidate.connect() as conn:
                identity = conn.execute(
                    text("SELECT current_database(),oid FROM pg_database WHERE datname=current_database()")
                ).one()
                if identity != (db_name, owner_oid):
                    raise RuntimeError("测试清理目标名称/OID 已变化，保留现场并拒绝恢复所有权")
                table_exists = conn.execute(
                    text("SELECT to_regclass('_temp_db_ownership') IS NOT NULL")
                ).scalar_one()
                if table_exists:
                    rows = conn.execute(text("SELECT token,database_oid FROM _temp_db_ownership")).all()
                    if len(rows) != 1 or rows[0] != (owner_token, owner_oid):
                        raise RuntimeError("检测到非本轮预期所有权，禁止清空或改写")
                    return
                conn.execute(text("CREATE TABLE _temp_db_ownership (token TEXT NOT NULL, database_oid BIGINT NOT NULL)"))
                conn.execute(
                    text("INSERT INTO _temp_db_ownership (token,database_oid) VALUES (:token,:oid)"),
                    {"token": owner_token, "oid": owner_oid},
                )
                conn.commit()
    finally:
        candidate.dispose()
        admin_engine.dispose()


def test_application_engine_uses_disposable_pytest_database():
    configured = make_url(str(engine.url)).database
    assert configured is not None
    assert re.fullmatch(r"waste_recycling_pytest_[a-z0-9_]+", configured)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT current_database()")).scalar_one() == configured


def test_unrelated_subprocess_does_not_inherit_session_drop_credentials():
    code = (
        "import os; print(sorted(k for k in os.environ if k in "
        "{'TEMP_DB_URL', 'TEMP_DB_OWNER_TOKEN', 'TEMP_DB_OWNER_OID'}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True,
        env=os.environ.copy(), timeout=10, check=True,
    )
    assert result.stdout.strip() == "[]"


def test_drop_temp_db_rejects_development_database():
    with pytest.raises(ValueError, match="拒绝删除非临时库"):
        drop_temp_db("postgresql+psycopg://waste:waste@localhost:5432/waste_recycling")


def test_drop_temp_db_rejects_another_runs_owner_token(session_db_identity):
    database_url, _, owner_oid = session_db_identity
    with pytest.raises(RuntimeError, match="所有权令牌不符"):
        drop_temp_db(database_url, "another-runs-token", owner_oid)
    # 拒绝后本轮数据库仍可用，没有被 FORCE 断开或删除。
    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1


def test_drop_temp_db_rejects_another_creation_oid(session_db_identity):
    database_url, owner_token, owner_oid = session_db_identity
    with pytest.raises(RuntimeError, match="OID 不符"):
        drop_temp_db(
            database_url,
            owner_token,
            owner_oid + 1,
        )
    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1


def test_failed_setup_cleans_through_creation_identity_guard(monkeypatch):
    original_drop = temp_db.drop_temp_db
    seen = {}

    def tracked_drop(database_url, owner_token=None, owner_oid=None, **kwargs):
        seen.update(url=database_url, token=owner_token, oid=owner_oid, allow=kwargs.get("_allow_uninitialized"))
        return original_drop(database_url, owner_token, owner_oid, **kwargs)

    def fail_migration(*args, **kwargs):
        raise RuntimeError("模拟迁移失败")

    monkeypatch.setattr(temp_db, "drop_temp_db", tracked_drop)
    monkeypatch.setattr(temp_db, "_run", fail_migration)
    with pytest.raises(RuntimeError, match="模拟迁移失败"):
        temp_db.create_temp_db("pytest", seed=False)
    assert re.fullmatch(r"waste_recycling_pytest_[a-z0-9_]+", make_url(seen["url"]).database or "")
    assert seen["token"]
    assert isinstance(seen["oid"], int) and seen["oid"] > 0
    assert seen["allow"] is False


def test_failed_setup_before_ownership_row_still_cleans_by_creation_oid(monkeypatch):
    original_engine = temp_db._engine
    original_drop = temp_db.drop_temp_db
    failed = False
    seen = {}

    class BrokenEngine:
        def begin(self):
            raise RuntimeError("模拟所有权表写入前失败")

        def dispose(self):
            pass

    def flaky_engine(database_url, **kwargs):
        nonlocal failed
        name = make_url(str(database_url)).database or ""
        if name.startswith("waste_recycling_pytest_") and not failed:
            failed = True
            return BrokenEngine()
        return original_engine(database_url, **kwargs)

    def tracked_drop(database_url, owner_token=None, owner_oid=None, **kwargs):
        seen.update(kwargs)
        return original_drop(database_url, owner_token, owner_oid, **kwargs)

    monkeypatch.setattr(temp_db, "_engine", flaky_engine)
    monkeypatch.setattr(temp_db, "drop_temp_db", tracked_drop)
    with pytest.raises(RuntimeError, match="模拟所有权表写入前失败"):
        temp_db.create_temp_db("pytest", seed=False)
    assert seen == {"_allow_uninitialized": True}


def test_uncertain_ownership_commit_never_drops_even_with_valid_ownership(monkeypatch):
    """A lost commit response preserves the DB even when the ownership row really committed."""
    original_engine = temp_db._engine
    original_drop = temp_db.drop_temp_db
    seen = {}

    class OwnershipConnection:
        """Freeze deletion authority at INSERT; later row reads are comparison only."""
        def __init__(self, real):
            self.real = real

        def execute(self, statement, parameters=None, **kwargs):
            if "INSERT INTO _temp_db_ownership" in str(statement):
                seen["frozen_token"] = parameters["token"]
                seen["frozen_oid"] = parameters["oid"]
            return self.real.execute(statement, parameters, **kwargs)

        def __getattr__(self, name):
            return getattr(self.real, name)

    class UncertainCommitEngine:
        def __init__(self, real):
            self.real = real

        def begin(self):
            @contextmanager
            def uncertain_commit():
                with self.real.begin() as conn:
                    yield OwnershipConnection(conn)
                # The ownership commit really succeeded; only its client result is unknown.
                seen["ownership_committed"] = True
                raise RuntimeError("模拟所有权提交响应丢失")

            return uncertain_commit()

        def dispose(self):
            self.real.dispose()

    def flaky_engine(database_url, **kwargs):
        parsed_url = make_url(database_url)
        name = parsed_url.database or ""
        if name.startswith("waste_recycling_pytest_") and not seen.get("wrapped"):
            seen.update(url=parsed_url.render_as_string(hide_password=False), wrapped=True)
            return UncertainCommitEngine(original_engine(database_url, **kwargs))
        return original_engine(database_url, **kwargs)

    def tracked_drop(database_url, owner_token=None, owner_oid=None, **kwargs):
        seen["drop_called"] = True
        return original_drop(database_url, owner_token, owner_oid, **kwargs)

    monkeypatch.setattr(temp_db, "_engine", flaky_engine)
    monkeypatch.setattr(temp_db, "drop_temp_db", tracked_drop)
    try:
        with pytest.raises(RuntimeError, match="提交结果未确认"):
            temp_db.create_temp_db("pytest", seed=False)
        assert seen["ownership_committed"] is True
        assert "drop_called" not in seen, "提交结果未知时，即使所有权完整也禁止 DROP"
        assert seen["frozen_token"] and seen["frozen_oid"]
        # The current row is evidence for comparison, never a source of deletion authority.
        check = original_engine(seen["url"])
        with check.connect() as conn:
            rows = conn.execute(text("SELECT token,database_oid FROM _temp_db_ownership")).all()
        check.dispose()
        assert rows == [(seen["frozen_token"], seen["frozen_oid"])]
        original_drop(seen["url"], seen["frozen_token"], seen["frozen_oid"])
        seen["dropped"] = True
    finally:
        if seen.get("url") and not seen.get("dropped"):
            if not seen.get("ownership_committed"):
                raise RuntimeError("真实所有权提交未确认，测试禁止兜底 DROP，数据库保留待人工核对")
            original_drop(seen["url"], seen["frozen_token"], seen["frozen_oid"])


def _pid_running(pid):
    import csv
    import io
    result = subprocess.run(
        ["tasklist.exe", "/FI", f"IMAGENAME eq python.exe", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    return any(
        len(row) >= 2 and row[0].strip('"').lower() == "python.exe" and row[1].strip('"') == str(pid)
        for row in csv.reader(io.StringIO(result.stdout))
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object 回归")
@pytest.mark.parametrize("root_exit_code", [0, 2])
def test_run_reaps_orphaned_child_and_grandchild_after_root_exit(root_exit_code):
    """Root completion must never bypass Job-wide descendant cleanup."""
    with tempfile.TemporaryDirectory(prefix="temp-db-job-") as directory:
        directory = Path(directory)
        pid_file = directory / "descendants.txt"
        script = directory / "orphan_tree.py"
        script.write_text(
            """import os
from pathlib import Path
import subprocess
import sys
import time

pid_file = Path(sys.argv[1])
assert not {"TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"}.intersection(os.environ), "子进程继承了会话库删除授权"
mode = sys.argv[2] if len(sys.argv) > 2 else "root"
if mode == "root":
    subprocess.Popen([sys.executable, __file__, str(pid_file), "child"])
    deadline = time.monotonic() + 5
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    raise SystemExit(int(sys.argv[3]))
if mode == "child":
    grandchild = subprocess.Popen([sys.executable, __file__, str(pid_file), "grandchild"])
    pid_file.write_text(f"{os.getpid()}\\n{grandchild.pid}\\n")
    time.sleep(60)
else:
    time.sleep(60)
""",
            encoding="utf-8",
        )
        with pytest.raises(RuntimeError, match="仍有后代"):
            temp_db._run(
                [sys.executable, str(script), str(pid_file), "root", str(root_exit_code)],
                "postgresql+psycopg://waste:waste@127.0.0.1:5432/waste_recycling_pytest_process_only",
            )
        descendants = [int(line) for line in pid_file.read_text().splitlines()]
        assert len(descendants) == 2
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and any(_pid_running(pid) for pid in descendants):
            time.sleep(0.05)
        assert not any(_pid_running(pid) for pid in descendants), f"后代未回收：{descendants}"


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object 绑定竞态回归")
def test_run_prevents_descendants_before_job_assignment(monkeypatch):
    """A delayed parent must not allow the command to spawn before Job assignment."""
    original_job = temp_db._WindowsJob

    class DelayedJob(original_job):
        def __init__(self, process):
            time.sleep(0.2)
            super().__init__(process)

    monkeypatch.setattr(temp_db, "_WindowsJob", DelayedJob)
    with tempfile.TemporaryDirectory(prefix="temp-db-job-race-") as directory:
        directory = Path(directory)
        pid_file = directory / "child.txt"
        script = directory / "early_child.py"
        script.write_text(
            """import os
import pathlib
import subprocess
import sys
import time
assert not {"TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"}.intersection(os.environ), "子进程继承了会话库删除授权"
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
pathlib.Path(sys.argv[1]).write_text(str(child.pid))
time.sleep(0.5)
""",
            encoding="utf-8",
        )
        child_pid = None
        try:
            with pytest.raises(RuntimeError, match="仍有后代"):
                temp_db._run(
                    [sys.executable, str(script), str(pid_file)],
                    "postgresql+psycopg://waste:waste@127.0.0.1:5432/waste_recycling_pytest_process_only",
                )
            child_pid = int(pid_file.read_text())
            assert not _pid_running(child_pid), f"绑定前创建的后代逃出 Job：{child_pid}"
        finally:
            if child_pid is None and pid_file.exists():
                child_pid = int(pid_file.read_text())
            # 绝不按裸数字 PID taskkill（PID 可能已被无关应用复用）；若仍有存活必须失败并保留现场。
            assert child_pid is None or not _pid_running(child_pid), f"后代未被 Job 回收，禁止盲杀复用 PID：{child_pid}"


@pytest.mark.skipif(os.name != "nt", reason="Windows 启动闸初始化隔离回归")
def test_run_gate_blocks_python_startup_hooks_before_job_assignment(monkeypatch):
    """sitecustomize must not run in the trusted gate before Job assignment."""
    original_job = temp_db._WindowsJob

    class DelayedJob(original_job):
        def __init__(self, process):
            time.sleep(0.2)
            super().__init__(process)

    monkeypatch.setattr(temp_db, "_WindowsJob", DelayedJob)
    with tempfile.TemporaryDirectory(prefix="temp-db-startup-hook-") as directory:
        directory = Path(directory)
        pid_file = directory / "startup-child.pid"
        (directory / "sitecustomize.py").write_text(
            """import os
from pathlib import Path
import subprocess
import sys
if len(sys.argv) > 1 and sys.argv[1].endswith('assigned'):
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
    Path(os.environ['TEMP_DB_TEST_STARTUP_PID']).write_text(str(child.pid))
""",
            encoding="utf-8",
        )
        monkeypatch.setenv("PYTHONPATH", str(directory))
        monkeypatch.setenv("TEMP_DB_TEST_STARTUP_PID", str(pid_file))
        child_pid = None
        try:
            temp_db._run(
                [sys.executable, "-c", "pass"],
                "postgresql+psycopg://waste:waste@127.0.0.1:5432/waste_recycling_pytest_process_only",
            )
            assert not pid_file.exists(), "启动闸在 Job 绑定前执行了 sitecustomize"
        finally:
            if pid_file.exists():
                child_pid = int(pid_file.read_text())
            assert child_pid is None or not _pid_running(child_pid), f"启动钩子子进程未被 Job 回收，禁止盲杀复用 PID：{child_pid}"


@pytest.mark.skipif(os.name != "nt", reason="Windows Job 禁删异常优先级回归")
def test_run_process_tree_uncertainty_cannot_be_masked_by_directory_cleanup(monkeypatch):
    """A later PermissionError must never hide an interrupted Job-empty proof."""
    class FakeProcess:
        pid = 424242

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    class FakeJob:
        def __init__(self, process):
            pass

        def close(self):
            pass

    class FailingCleanupDirectory:
        def __init__(self, path):
            self.path = path

        def __enter__(self):
            return self.path

        def __exit__(self, *args):
            raise PermissionError("模拟启动门目录清理失败")

    def interrupted_reap(*args):
        raise KeyboardInterrupt("模拟最终 Job 复核中断")

    with tempfile.TemporaryDirectory(prefix="temp-db-cleanup-mask-") as directory:
        monkeypatch.setattr(temp_db.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())
        monkeypatch.setattr(temp_db, "_WindowsJob", FakeJob)
        monkeypatch.setattr(temp_db, "_reap_windows_job", interrupted_reap)
        monkeypatch.setattr(temp_db.tempfile, "TemporaryDirectory", lambda **kwargs: FailingCleanupDirectory(directory))
        with pytest.raises(temp_db.ProcessTreeCleanupError, match="子进程树未确认退出"):
            temp_db._run(
                [sys.executable, "-c", "pass"],
                "postgresql+psycopg://waste:waste@127.0.0.1:5432/waste_recycling_pytest_process_only",
            )


@pytest.mark.skipif(os.name != "nt", reason="Windows 启动前失败语义")
def test_pre_launch_file_failure_is_not_process_tree_uncertainty(monkeypatch):
    """No process exists before Popen, so an early file error must not preserve the DB."""
    def fail_before_launch(**kwargs):
        raise PermissionError("模拟启动前临时文件创建失败")

    monkeypatch.setattr(temp_db.tempfile, "TemporaryFile", fail_before_launch)
    with pytest.raises(PermissionError, match="启动前临时文件"):
        temp_db._run(
            [sys.executable, "-c", "pass"],
            "postgresql+psycopg://waste:waste@127.0.0.1:5432/waste_recycling_pytest_process_only",
        )


def test_process_tree_cleanup_failure_blocks_temp_db_drop(monkeypatch):
    class FailedJob:
        def active_pids(self):
            return {424242, 424243}

        def terminate(self):
            raise temp_db.ProcessTreeCleanupError("模拟 Job 终止失败")

    with pytest.raises(temp_db.ProcessTreeCleanupError, match="模拟 Job 终止失败"):
        temp_db._reap_windows_job(FailedJob(), 424242)

    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    original_drop = temp_db.drop_temp_db
    original_engine = temp_db._engine
    database_uuid, owner_uuid = uuid.uuid4(), uuid.uuid4()
    identities = iter((database_uuid, owner_uuid))
    monkeypatch.setattr(temp_db.uuid, "uuid4", lambda: next(identities))
    seen = {"owner_token": owner_uuid.hex}
    target_name = f"waste_recycling_pytest_{os.getpid()}_{database_uuid.hex[:8]}"

    class FreezingConnection:
        def __init__(self, real):
            self.real = real

        def execute(self, statement, parameters=None, **kwargs):
            if "INSERT INTO _temp_db_ownership" in str(statement):
                seen["owner_token"] = parameters["token"]
                seen["owner_oid"] = parameters["oid"]
            return self.real.execute(statement, parameters, **kwargs)

        def __getattr__(self, name):
            return getattr(self.real, name)

    class FreezingEngine:
        def __init__(self, real):
            self.real = real

        def begin(self):
            @contextmanager
            def freezing_begin():
                with self.real.begin() as conn:
                    yield FreezingConnection(conn)

            return freezing_begin()

        def __getattr__(self, name):
            return getattr(self.real, name)

    def freezing_engine(database_url, **kwargs):
        real = original_engine(database_url, **kwargs)
        if make_url(database_url).database == target_name:
            return FreezingEngine(real)
        return real

    def fail_process_tree(command, database_url):
        # _run starts only after ownership commit; both values were frozen at INSERT.
        seen["url"] = database_url
        assert seen["owner_oid"] and seen["owner_token"]
        raise temp_db.ProcessTreeCleanupError("模拟进程树回收失败")

    def tracked_drop(*args, **kwargs):
        seen["drop_called"] = True
        return original_drop(*args, **kwargs)

    monkeypatch.setattr(temp_db, "_engine", freezing_engine)
    monkeypatch.setattr(temp_db, "_run", fail_process_tree)
    monkeypatch.setattr(temp_db, "drop_temp_db", tracked_drop)
    try:
        with pytest.raises(RuntimeError, match="子进程树未确认退出"):
            temp_db.create_temp_db("pytest", seed=False)
        assert "drop_called" not in seen, "进程树未确认退出时不得进入临时库 DROP"
        original_drop(seen["url"], seen["owner_token"], seen["owner_oid"])
        seen.pop("url")
    finally:
        if seen.get("url"):
            original_drop(seen["url"], seen["owner_token"], seen["owner_oid"])
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_initialized_ownership_loss_blocks_failed_setup_cleanup(monkeypatch):
    original_engine = temp_db._engine
    original_drop = temp_db.drop_temp_db
    seen = {}

    def tracked_drop(database_url, owner_token=None, owner_oid=None, **kwargs):
        seen.update(url=database_url, token=owner_token, oid=owner_oid, allow=kwargs.get("_allow_uninitialized"))
        return original_drop(database_url, owner_token, owner_oid, **kwargs)

    def sabotage_migration(command, database_url):
        seen["url"] = database_url
        engine = original_engine(database_url)
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE _temp_db_ownership"))
        seen["ownership_removed"] = True
        engine.dispose()
        raise RuntimeError("模拟迁移删除所有权表")

    monkeypatch.setattr(temp_db, "_run", sabotage_migration)
    monkeypatch.setattr(temp_db, "drop_temp_db", tracked_drop)
    try:
        with pytest.raises(RuntimeError, match="安全清理失败"):
            temp_db.create_temp_db("pytest", seed=False)
        assert seen["allow"] is False
    finally:
        if seen.get("url"):
            # Restore the exact ownership row, then use the same public guarded cleanup.
            # Only a table this test proved it removed may be restored.
            if seen.get("ownership_removed"):
                _restore_ownership_removed_by_test(seen["url"], seen["token"], seen["oid"])
            original_drop(seen["url"], seen["token"], seen["oid"])


def test_ownership_change_while_waiting_for_drop_lock_is_rechecked(monkeypatch):
    """A writer changing ownership while DROP waits must invalidate the deletion."""
    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    url = temp_db.create_temp_db("pytest", seed=False)
    token = os.environ["TEMP_DB_OWNER_TOKEN"]
    oid = int(os.environ["TEMP_DB_OWNER_OID"])
    db_name = make_url(url).database or ""
    original_engine = temp_db._engine
    original_lock = temp_db._database_lock
    drop_entered = threading.Event()
    drop_ident = None
    ownership_removed = False
    errors = []

    @contextmanager
    def tracked_lock(engine, database_name):
        if threading.get_ident() == drop_ident:
            drop_entered.set()
        with original_lock(engine, database_name) as conn:
            yield conn

    def wait_and_drop():
        nonlocal drop_ident
        drop_ident = threading.get_ident()
        try:
            drop_temp_db(url, token, oid)
        except BaseException as exc:  # surfaced in the main thread below
            errors.append(exc)

    monkeypatch.setattr(temp_db, "_database_lock", tracked_lock)
    blocker = original_engine(temp_db._admin_url(url), isolation_level="AUTOCOMMIT")
    try:
        with original_lock(blocker, db_name):
            thread = threading.Thread(target=wait_and_drop)
            thread.start()
            assert drop_entered.wait(5), "删除线程未进入 advisory lock 临界区"
            sabotage = original_engine(url)
            with sabotage.begin() as conn:
                conn.execute(text("DROP TABLE _temp_db_ownership"))
            ownership_removed = True
            sabotage.dispose()
        thread.join(15)
        assert not thread.is_alive(), "删除线程未在有界时间内退出"
        assert len(errors) == 1 and "所有权表或记录缺失" in str(errors[0])
        check = original_engine(url)
        with check.connect() as conn:
            assert conn.execute(text("SELECT current_database()")).scalar_one() == db_name
        check.dispose()

        # Restore only this test's deliberate table removal, then use the public guard.
        _restore_ownership_removed_by_test(url, token, oid)
        drop_temp_db(url, token, oid)
        url = ""
    finally:
        blocker.dispose()
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if url:
            if ownership_removed:
                _restore_ownership_removed_by_test(url, token, oid)
            drop_temp_db(url, token, oid)


def test_failed_test_cleanup_does_not_overwrite_changed_ownership():
    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    url = temp_db.create_temp_db("pytest", seed=False)
    original_token = os.environ["TEMP_DB_OWNER_TOKEN"]
    changed_token = "changed-by-this-test"
    oid = int(os.environ["TEMP_DB_OWNER_OID"])
    change_engine = temp_db._engine(url)

    def restore_created_identity():
        with change_engine.begin() as conn:
            rows = conn.execute(text("SELECT token,database_oid FROM _temp_db_ownership")).all()
            if rows == [(changed_token, oid)]:
                result = conn.execute(
                    text("UPDATE _temp_db_ownership SET token=:original WHERE token=:changed AND database_oid=:oid"),
                    {"original": original_token, "changed": changed_token, "oid": oid},
                )
                if result.rowcount != 1:
                    raise RuntimeError("测试所有权恢复竞态，保留现场")
            elif rows != [(original_token, oid)]:
                raise RuntimeError("检测到非本测试写入的所有权，禁止覆盖或删除")

    try:
        with change_engine.begin() as conn:
            result = conn.execute(
                text("UPDATE _temp_db_ownership SET token=:changed WHERE token=:original AND database_oid=:oid"),
                {"changed": changed_token, "original": original_token, "oid": oid},
            )
            assert result.rowcount == 1, "原始所有权已变化，不得覆盖"
        with pytest.raises(RuntimeError, match="非本轮预期所有权"):
            _restore_ownership_removed_by_test(url, original_token, oid)
        with change_engine.connect() as conn:
            assert conn.execute(text("SELECT token FROM _temp_db_ownership")).scalar_one() == changed_token
        with pytest.raises(RuntimeError, match="所有权令牌不符"):
            drop_temp_db(url, original_token, oid)
        restore_created_identity()
        drop_temp_db(url, original_token, oid)
        url = ""
    finally:
        change_engine.dispose()
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if url:
            restore_created_identity()
            drop_temp_db(url, original_token, oid)


def test_drop_holds_ownership_table_lock_until_force(monkeypatch):
    """A writer must remain blocked after ownership verification until DROP FORCE."""
    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    url = temp_db.create_temp_db("pytest", seed=False)
    token = os.environ["TEMP_DB_OWNER_TOKEN"]
    oid = int(os.environ["TEMP_DB_OWNER_OID"])
    db_name = make_url(url).database or ""
    original_engine = temp_db._engine
    original_lock = temp_db._database_lock
    drop_reached = threading.Event()
    allow_drop = threading.Event()
    writer_started = threading.Event()
    writer_done = threading.Event()
    drop_ident = None
    drop_errors = []
    writer_errors = []
    writer_committed = []

    class PausingAdminConnection:
        def __init__(self, connection):
            self.connection = connection

        def execute(self, statement, *args, **kwargs):
            if "DROP DATABASE" in str(statement):
                drop_reached.set()
                if not allow_drop.wait(10):
                    raise RuntimeError("测试未能在 10 秒内放行 DROP")
            return self.connection.execute(statement, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(self.connection, name)

    @contextmanager
    def pausing_lock(engine, database_name):
        with original_lock(engine, database_name) as conn:
            if threading.get_ident() == drop_ident:
                yield PausingAdminConnection(conn)
            else:
                yield conn

    def pause_before_drop():
        nonlocal drop_ident
        drop_ident = threading.get_ident()
        try:
            drop_temp_db(url, token, oid)
        except BaseException as exc:
            drop_errors.append(exc)

    writer_engine = original_engine(url, isolation_level="AUTOCOMMIT")
    monitor_engine = original_engine(url)

    def concurrent_writer():
        try:
            with writer_engine.connect() as conn:
                writer_started.set()
                conn.execute(
                    text("INSERT INTO _temp_db_ownership (token,database_oid) VALUES ('concurrent-writer',:oid)"),
                    {"oid": oid},
                )
                writer_committed.append(True)
        except BaseException as exc:
            writer_errors.append(exc)
        finally:
            writer_done.set()

    monkeypatch.setattr(temp_db, "_database_lock", pausing_lock)
    drop_thread = threading.Thread(target=pause_before_drop)
    writer_thread = threading.Thread(target=concurrent_writer)
    try:
        drop_thread.start()
        assert drop_reached.wait(10), "DROP 未到达所有权核验后的临界区"
        writer_thread.start()
        assert writer_started.wait(5), "并发写入线程未启动"
        lock_wait_seen = False
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with monitor_engine.connect() as conn:
                waiting = conn.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE datname=current_database() AND pid<>pg_backend_pid() "
                        "AND query LIKE '%INSERT INTO _temp_db_ownership%' AND wait_event_type='Lock'"
                    )
                ).scalar_one()
            if waiting:
                lock_wait_seen = True
                break
            assert not writer_done.is_set(), f"写入未进入锁等待便结束：{writer_errors or writer_committed}"
            time.sleep(0.05)
        assert lock_wait_seen, "未在 PostgreSQL 中观察到所有权写入的 Lock 等待"
        assert not writer_done.is_set(), "进入 Lock 等待的写入不得提前完成"
        allow_drop.set()
        drop_thread.join(15)
        writer_thread.join(15)
        assert not drop_thread.is_alive() and not writer_thread.is_alive()
        assert not drop_errors
        assert writer_errors and not writer_committed, "DROP FORCE 应终止被阻塞写入，且写入不得提交"
        admin = original_engine(temp_db._admin_url(url))
        with admin.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM pg_database WHERE datname=:name"), {"name": db_name}).scalar_one() == 0
        admin.dispose()
        url = ""
    finally:
        allow_drop.set()
        if drop_thread.is_alive():
            drop_thread.join(15)
        if writer_thread.is_alive():
            writer_thread.join(15)
        writer_engine.dispose()
        monitor_engine.dispose()
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if url:
            # If an unexpected writer committed, the public guard must reject and preserve it.
            drop_temp_db(url, token, oid)


def test_drop_temp_db_refuses_mismatched_admin_and_target_instances(monkeypatch):
    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    database_url = temp_db.create_temp_db("pytest", seed=False)
    owner_token = os.environ["TEMP_DB_OWNER_TOKEN"]
    owner_oid = int(os.environ["TEMP_DB_OWNER_OID"])
    for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
        os.environ.pop(key, None)

    def fake_identity(conn):
        if conn.engine.url.database == "postgres":
            return ("111111111111", "127.0.0.1", 5432)
        return ("222222222222", "127.0.0.1", 5432)

    original_identity = temp_db._instance_identity
    monkeypatch.setattr(temp_db, "_instance_identity", fake_identity)
    dropped = False
    try:
        with pytest.raises(RuntimeError, match="实例.*不一致"):
            drop_temp_db(database_url, owner_token, owner_oid)
        # 若拒绝逻辑缺失且误删了该独立临时库，上方 pytest.raises 已失败；这里确认库仍存在。
        check = temp_db._engine(database_url)
        with check.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
        check.dispose()
        # 创建时冻结的实例身份（instance_key）漂移也必须拒绝，即便当前 admin/target 两连接彼此一致。
        monkeypatch.setattr(temp_db, "_instance_identity", original_identity)
        orig_key_conn = temp_db._engine(database_url)
        with orig_key_conn.begin() as conn:
            orig_key = conn.execute(text("SELECT instance_key FROM _temp_db_ownership")).scalar_one()
            assert orig_key and orig_key != "drifted-other-instance"
        try:
            with orig_key_conn.begin() as conn:
                conn.execute(text("UPDATE _temp_db_ownership SET instance_key='drifted-other-instance'"))
            with pytest.raises(RuntimeError, match="创建时实例身份不符"):
                drop_temp_db(database_url, owner_token, owner_oid)
        finally:
            with orig_key_conn.begin() as conn:
                conn.execute(text("UPDATE _temp_db_ownership SET instance_key=:k"), {"k": orig_key})
            orig_key_conn.dispose()
        # 临界区无其他后端开关：存在其他连接时必须拒绝 DROP。
        extra_conn = temp_db._engine(database_url)
        extra_c = extra_conn.connect()
        try:
            with pytest.raises(RuntimeError, match="其他后端连接"):
                drop_temp_db(database_url, owner_token, owner_oid, _require_no_other_backends=True)
        finally:
            extra_c.close()
            extra_conn.dispose()
    finally:
        monkeypatch.setattr(temp_db, "_instance_identity", original_identity)
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        admin = temp_db._engine(temp_db._admin_url(database_url), isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname=:n"), {"n": make_url(database_url).database}).scalar_one_or_none()
        admin.dispose()
        if exists:
            drop_temp_db(database_url, owner_token, owner_oid)


def test_ownership_insert_failure_does_not_leak_token_in_exception():
    secret_token = "secret-owner-token-must-not-leak-9f8e7d6c5b"
    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    url = temp_db.create_temp_db("pytest", seed=False)
    owner_token = os.environ["TEMP_DB_OWNER_TOKEN"]
    owner_oid = int(os.environ["TEMP_DB_OWNER_OID"])
    for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
        os.environ.pop(key, None)
    try:
        seed = temp_db._engine(url)
        with seed.begin() as conn:
            conn.execute(text(
                "CREATE OR REPLACE FUNCTION reject_ownership_insert() RETURNS trigger AS "
                "$$ BEGIN RAISE EXCEPTION 'simulated insert failure'; END; $$ LANGUAGE plpgsql"
            ))
            conn.execute(text(
                "CREATE TRIGGER reject_ownership_insert BEFORE INSERT ON _temp_db_ownership "
                "FOR EACH ROW EXECUTE FUNCTION reject_ownership_insert()"
            ))
        seed.dispose()
        engine = temp_db._engine(url)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("INSERT INTO _temp_db_ownership (token,database_oid) VALUES (:token,:oid)"),
                    {"token": secret_token, "oid": 12345},
                )
        except Exception as exc:
            import traceback
            rendered = "\n".join([
                traceback.format_exc(), str(exc), repr(exc), repr(exc.__cause__), repr(getattr(exc, "orig", None)),
            ])
            assert secret_token not in rendered, "异常或异常链泄漏了所有权 token"
        else:
            raise AssertionError("触发器未让 INSERT 失败")
        finally:
            engine.dispose()
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        drop_temp_db(url, owner_token, owner_oid)


def _install_flaky_drop(monkeypatch, failures_before_success, orig_error_factory):
    from sqlalchemy.engine import Connection
    real_execute = Connection.execute
    drop_calls = []

    def flaky_execute(self, statement, parameters=None, *args, **kwargs):
        sql = str(statement)
        if sql.startswith('DROP DATABASE "') and sql.endswith('WITH (FORCE)'):
            drop_calls.append(sql)
            if len(drop_calls) <= failures_before_success:
                raise orig_error_factory(sql, parameters or {})
        return real_execute(self, statement, parameters, *args, **kwargs)

    monkeypatch.setattr(Connection, "execute", flaky_execute)
    return drop_calls, real_execute


def test_drop_temp_db_retries_transient_backend_termination_failure(monkeypatch):
    from sqlalchemy.exc import ProgrammingError
    from psycopg.errors import InsufficientPrivilege

    database_url = temp_db.create_temp_db("pytest", seed=False)
    owner_token = os.environ["TEMP_DB_OWNER_TOKEN"]
    owner_oid = int(os.environ["TEMP_DB_OWNER_OID"])
    for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
        os.environ.pop(key, None)

    drop_calls, real_execute = _install_flaky_drop(
        monkeypatch, 2,
        lambda sql, params: ProgrammingError(sql, params, InsufficientPrivilege("permission denied to terminate process")),
    )
    try:
        dropped = drop_temp_db(database_url, owner_token, owner_oid)
        assert dropped == make_url(database_url).database
        assert len(drop_calls) == 3
        drop_calls.clear()
    finally:
        from sqlalchemy.engine import Connection
        monkeypatch.setattr(Connection, "execute", real_execute)
        admin = temp_db._engine(temp_db._admin_url(database_url), isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname=:n"), {"n": make_url(database_url).database}).scalar_one_or_none()
        admin.dispose()
        if exists:
            drop_temp_db(database_url, owner_token, owner_oid)


def test_drop_temp_db_does_not_retry_non_transient_drop_error(monkeypatch):
    from sqlalchemy.exc import ProgrammingError
    from psycopg.errors import SyntaxError

    database_url = temp_db.create_temp_db("pytest", seed=False)
    owner_token = os.environ["TEMP_DB_OWNER_TOKEN"]
    owner_oid = int(os.environ["TEMP_DB_OWNER_OID"])
    for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
        os.environ.pop(key, None)

    drop_calls, real_execute = _install_flaky_drop(
        monkeypatch, 99,
        lambda sql, params: ProgrammingError(sql, params, SyntaxError("simulated syntax error")),
    )
    try:
        with pytest.raises(ProgrammingError):
            drop_temp_db(database_url, owner_token, owner_oid)
        assert len(drop_calls) == 1
        drop_calls.clear()
    finally:
        from sqlalchemy.engine import Connection
        monkeypatch.setattr(Connection, "execute", real_execute)
        admin = temp_db._engine(temp_db._admin_url(database_url), isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname=:n"), {"n": make_url(database_url).database}).scalar_one_or_none()
        admin.dispose()
        if exists:
            drop_temp_db(database_url, owner_token, owner_oid)
