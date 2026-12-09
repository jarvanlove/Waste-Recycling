import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app


TEST_ADMIN_TOKEN = "test-admin-token"
TEST_SESSION_SECRET = "test-session-secret"  # 0.14.0：会话凭证验签的确定性密钥


@pytest.fixture()
def client():
    from app.config import Settings, get_settings

    # 显式清空全部外部凭据：pydantic-settings 对未传字段会回退读根 .env，
    # 测试必须 hermetic，不得触真 key/真微信接口（0.13.0 起 LLM/登录用例依赖此隔离）；
    # 0.14.0 修复轮：mock 闸与 TTL 也显式钉值——根 .env 的任何本地覆盖都不得漏进测试
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql+psycopg://waste:waste@localhost:5432/waste_recycling",
        admin_token=TEST_ADMIN_TOKEN,
        wechat_appid="", wechat_secret="",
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
    """单事务：端点与测试共用同一连接，结束回滚，不污染开发库。"""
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
