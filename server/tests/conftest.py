import atexit
import os
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

# 在导入 app.database 前建一次性数据库并切换 DATABASE_URL，确保模块级 engine 永不连开发库。
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "db"))
from temp_db import create_temp_db, drop_temp_db  # noqa: E402
from app.config import get_settings  # noqa: E402

TEST_DATABASE_URL = create_temp_db("pytest")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
get_settings.cache_clear()
TEST_DB_OWNER_TOKEN = os.environ["TEMP_DB_OWNER_TOKEN"]
TEST_DB_OWNER_OID = int(os.environ["TEMP_DB_OWNER_OID"])
for key in ("TEMP_DB_URL", "TEMP_DB_OWNER_TOKEN", "TEMP_DB_OWNER_OID"):
    os.environ.pop(key, None)
atexit.register(drop_temp_db, TEST_DATABASE_URL, TEST_DB_OWNER_TOKEN, TEST_DB_OWNER_OID)


@pytest.fixture(scope="session")
def session_db_identity():
    return TEST_DATABASE_URL, TEST_DB_OWNER_TOKEN, TEST_DB_OWNER_OID

try:
    from app.database import engine, get_db  # noqa: E402
    from app.main import app  # noqa: E402
    from sqlalchemy import text  # noqa: E402

    # 导入顺序只是手段，实际 engine 与数据库身份才是硬保证；若被提前导入则立即失败。
    with engine.connect() as conn:
        actual_database = conn.execute(text("SELECT current_database()")).scalar_one()
    if engine.url.database != actual_database or actual_database != make_url(TEST_DATABASE_URL).database:
        raise RuntimeError(f"pytest engine 身份不符：{actual_database}")
except BaseException:
    drop_temp_db(TEST_DATABASE_URL, TEST_DB_OWNER_TOKEN, TEST_DB_OWNER_OID)
    atexit.unregister(drop_temp_db)
    raise


TEST_ADMIN_TOKEN = "test-admin-token"
TEST_SESSION_SECRET = "test-session-secret"  # 0.14.0：会话凭证验签的确定性密钥


@pytest.fixture(scope="session", autouse=True)
def isolated_test_database():
    yield
    engine.dispose()
    drop_temp_db(TEST_DATABASE_URL, TEST_DB_OWNER_TOKEN, TEST_DB_OWNER_OID)
    atexit.unregister(drop_temp_db)


@pytest.fixture()
def client():
    from app.config import Settings

    # 显式清空全部外部凭据：pydantic-settings 对未传字段会回退读根 .env，
    # 测试必须 hermetic，不得触真 key/真微信接口（0.13.0 起 LLM/登录用例依赖此隔离）；
    # 0.14.0 修复轮：mock 闸与 TTL 也显式钉值——根 .env 的任何本地覆盖都不得漏进测试
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url=TEST_DATABASE_URL,
        admin_token=TEST_ADMIN_TOKEN,
        wechat_appid="", wechat_secret="",
        wechat_tpl_accept="", wechat_tpl_reslot="", wechat_tpl_done="",
        minimax_api_key="", minimax_base_url="",
        deepseek_api_key="", deepseek_base_url="",
        mock_login_enabled=True,  # 10 个迁移测试文件走 mock- 直通，钉死不受本地 .env 影响
        session_secret=TEST_SESSION_SECRET,  # 0.14.0：Bearer 用例依赖确定性密钥
        session_ttl_seconds=604800,  # 登录回执 expires_in 断言依赖默认值
    )
    yield TestClient(app)
    app.dependency_overrides.pop(get_settings, None)


@pytest.fixture()
def db_connection():
    """单事务：端点与测试共用同一连接，结束回滚；整个 session 使用一次性数据库。"""
    conn = engine.connect()
    transaction = conn.begin()

    def override_get_db():
        db = Session(bind=conn)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield Session(bind=conn)
    app.dependency_overrides.pop(get_db, None)
    transaction.rollback()
    conn.close()
