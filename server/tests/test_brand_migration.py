"""0.21.0：真实 Alembic 前向迁移只升级已知旧默认品牌。"""
import os
from pathlib import Path
import sys

import pytest
from sqlalchemy import create_engine, text
from temp_db import ProcessTreeCleanupError, _run, create_temp_db, drop_temp_db

SERVER_ROOT = Path(__file__).resolve().parents[1]


def _alembic(database_url: str, *args: str) -> None:
    _run(
        [sys.executable, "-m", "alembic", "-c", str(SERVER_ROOT / "alembic.ini"), *args],
        database_url,
    )


def test_brand_migration_upgrades_both_legacy_defaults_and_preserves_custom_name():
    saved_env = {key: os.environ.get(key) for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID")}
    database_url = None
    engine = None
    failure = None
    try:
        database_url = create_temp_db("pytest", seed=False)
        owner_token = os.environ["TEMP_DB_OWNER_TOKEN"]
        owner_oid = int(os.environ["TEMP_DB_OWNER_OID"])
        engine = create_engine(database_url, connect_args={"connect_timeout": 10})
        for original, expected in (("昨日仓", "仓笑"), ("青山回收站", "仓笑"), ("我的回收站", "我的回收站")):
            _alembic(database_url, "downgrade", "e6f7a8b9c0d1")
            with engine.begin() as conn:
                conn.execute(text("UPDATE site_settings SET name=:name WHERE id=1"), {"name": original})
            _alembic(database_url, "upgrade", "a1b2c3d4e5f6")
            with engine.connect() as conn:
                actual = conn.execute(text("SELECT name FROM site_settings WHERE id=1")).scalar_one()
            assert actual == expected
    except BaseException as exc:
        failure = exc
        raise
    finally:
        try:
            if engine is not None:
                engine.dispose()
            if database_url is not None and not isinstance(failure, ProcessTreeCleanupError):
                drop_temp_db(database_url, owner_token, owner_oid)
        finally:
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_brand_migration_process_tree_failure_preserves_database(monkeypatch):
    """A failed descendant cleanup must not fall through to unconditional DROP."""
    database_url = "postgresql+psycopg://waste:waste@localhost:5432/waste_recycling_pytest_brand_guard"
    drop_calls = []

    def fake_create(prefix, seed=False):
        os.environ["TEMP_DB_URL"] = database_url
        os.environ["TEMP_DB_OWNER_TOKEN"] = "frozen-brand-token"
        os.environ["TEMP_DB_OWNER_OID"] = "123456"
        return database_url

    class FakeEngine:
        def dispose(self):
            pass

    def fail_alembic(*args):
        raise ProcessTreeCleanupError("模拟品牌迁移后代未确认退出")

    monkeypatch.setattr(sys.modules[__name__], "create_temp_db", fake_create)
    monkeypatch.setattr(sys.modules[__name__], "create_engine", lambda *args, **kwargs: FakeEngine())
    monkeypatch.setattr(sys.modules[__name__], "_alembic", fail_alembic)
    monkeypatch.setattr(sys.modules[__name__], "drop_temp_db", lambda *args: drop_calls.append(args))

    with pytest.raises(ProcessTreeCleanupError, match="后代未确认退出"):
        test_brand_migration_upgrades_both_legacy_defaults_and_preserves_custom_name()
    assert drop_calls == []
