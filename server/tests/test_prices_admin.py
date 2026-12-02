from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.entities import Category, PriceChangeLog, PriceItem, PriceList


def _make_category(db: Session, name: str, pricing_type: str = "weight") -> Category:
    parent = Category(name=f"测试大类-{name}", pricing_type="weight")
    db.add(parent)
    db.flush()
    category = Category(name=name, parent_id=parent.id, pricing_type=pricing_type)
    db.add(category)
    db.flush()
    return category


def _clear_prices(db: Session) -> None:
    db.execute(delete(PriceChangeLog))
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def test_put_creates_today_list_and_reads_back(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试纸板")
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "0.80"}]})
    assert resp.status_code == 200
    rows = {r["category_id"]: r for r in resp.json()["items"]}
    assert rows[category.id]["unit_price"] == "0.80"
    assert rows[category.id]["unit"] == "kg"

    got = client.get("/api/prices/categories")
    rows = {r["category_id"]: r for r in got.json()["items"]}
    assert rows[category.id]["unit_price"] == "0.80"


def test_price_change_writes_log(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试铜")
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "40.00"}]})
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "42.50"}]})
    resp = client.get(f"/api/prices/changes?category_id={category.id}")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["old_price"] == "40.00"
    assert items[0]["new_price"] == "42.50"


def test_same_price_put_is_idempotent(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试铝")
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.00"}]})
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.00"}]})
    today = date.today().isoformat()
    lists = db_connection.scalar(
        select(func.count()).select_from(PriceList).where(PriceList.effective_date == today)
    )
    logs = db_connection.scalar(select(func.count()).select_from(PriceChangeLog))
    assert lists == 1
    assert logs == 0


def test_unit_price_string_and_number_both_two_decimals(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试不锈钢")
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.5"}]})
    rows = {r["category_id"]: r for r in resp.json()["items"]}
    assert rows[category.id]["unit_price"] == "12.50"

    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": 5}]})
    rows = {r["category_id"]: r for r in resp.json()["items"]}
    assert rows[category.id]["unit_price"] == "5.00"
    stored = db_connection.scalar(
        select(PriceItem.unit_price)
        .join(PriceList, PriceItem.price_list_id == PriceList.id)
        .where(PriceList.effective_date == date.today().isoformat(), PriceItem.category_id == category.id)
    )
    assert stored == Decimal("5.00")
