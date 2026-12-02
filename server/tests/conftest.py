import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app


@pytest.fixture()
def client():
    return TestClient(app)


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
