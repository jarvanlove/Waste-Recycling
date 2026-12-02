from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.entities import Category, PriceChangeLog, PriceItem, PriceList


def _clear_prices(db: Session) -> None:
    db.execute(delete(PriceChangeLog))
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
    assert resp.json() == {"date": date.today().isoformat(), "effective_date": None, "items": []}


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


def test_today_items_carry_prev_price_and_effective_date(client, db_connection):
    """今日价目条目带昨日价与价目生效日：今日已发布时 prev=昨日价，未发布时 prev=现价（涨跌为平）。"""
    _clear_prices(db_connection)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    today = date.today().isoformat()
    category = Category(name="测试涨跌品类", pricing_type="weight")
    db_connection.add(category)
    db_connection.flush()
    for effective_date, price in [(yesterday, "1.20"), (today, "1.30")]:
        price_list = PriceList(effective_date=effective_date)
        db_connection.add(price_list)
        db_connection.flush()
        db_connection.add(PriceItem(
            price_list_id=price_list.id, category_id=category.id,
            unit_price=Decimal(price), unit="kg",
        ))
    db_connection.flush()

    body = client.get("/api/prices/today").json()
    assert body["effective_date"] == today
    assert body["items"][0]["unit_price"] == "1.30"
    assert body["items"][0]["prev_price"] == "1.20"

    # 未发布今日价目：回退昨日，prev 与现价相同
    _clear_prices(db_connection)
    _make_price_list(db_connection, yesterday, "1.20")
    body = client.get("/api/prices/today").json()
    assert body["effective_date"] == yesterday
    assert body["items"][0]["unit_price"] == "1.20"
    assert body["items"][0]["prev_price"] == "1.20"
