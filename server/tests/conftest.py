import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app


TEST_ADMIN_TOKEN = "test-admin-token"


@pytest.fixture()
def client():
    from app.config import Settings, get_settings

    # 显式清空全部外部凭据：pydantic-settings 对未传字段会回退读根 .env，
    # 测试必须 hermetic，不得触真 key/真微信接口（0.13.0 起 LLM/登录用例依赖此隔离）
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql+psycopg://waste:waste@localhost:5432/waste_recycling",
        admin_token=TEST_ADMIN_TOKEN,
        wechat_appid="", wechat_secret="",
        minimax_api_key="", minimax_base_url="",
        deepseek_api_key="", deepseek_base_url="",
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
