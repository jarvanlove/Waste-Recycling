from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.main import app
from app.models.entities import Category, PriceItem, PriceList


@pytest.fixture()
def db_connection():
    """单事务：端点与测试共用同一连接，结束回滚，不污染开发库。"""
    conn = engine.connect()
    transaction = conn.begin()
    session_factory = lambda: Session(bind=conn)  # noqa: E731

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield session_factory()
    app.dependency_overrides.pop(get_db, None)
    transaction.rollback()
    conn.close()


def _clear_prices(db: Session) -> None:
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def _make_price_list(db: Session, effective_date: str, unit_price: str) -> None:
    category = Category(name=f"测试品类-{effective_date}", pricing_type="weight")
    db.add(category)
    db.flush()
    price_list = PriceList(effective_date=effective_date)
    db.add(price_list)
    db.flush()
    db.add(PriceItem(
        price_list_id=price_list.id,
        category_id=category.id,
        unit_price=Decimal(unit_price),
        unit="kg",
    ))
    db.flush()


def test_today_empty_database(client, db_connection):
    _clear_prices(db_connection)
    resp = client.get("/api/prices/today")
    assert resp.status_code == 200
    assert resp.json() == {"date": date.today().isoformat(), "items": []}


def test_today_falls_back_to_latest_past_list(client, db_connection):
    _clear_prices(db_connection)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _make_price_list(db_connection, yesterday, "1.20")
    resp = client.get("/api/prices/today")
    assert resp.status_code == 200
    body = resp.json()
    assert body["date"] == date.today().isoformat()
    assert len(body["items"]) == 1
    assert body["items"][0]["unit_price"] == "1.20"
    assert body["items"][0]["unit"] == "kg"


def test_today_prefers_todays_list(client, db_connection):
    _clear_prices(db_connection)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    today = date.today().isoformat()
    _make_price_list(db_connection, yesterday, "1.20")
    _make_price_list(db_connection, today, "2.50")
    resp = client.get("/api/prices/today")
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["unit_price"] == "2.50"
    assert body["items"][0]["category_name"].endswith(today)
