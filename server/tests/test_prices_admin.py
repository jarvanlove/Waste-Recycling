from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.entities import Category, PriceChangeLog, PriceItem, PriceList

H = {"X-Admin-Token": "test-admin-token"}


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
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "0.80"}]}, headers=H)
    assert resp.status_code == 200
    rows = {r["category_id"]: r for r in resp.json()["items"]}
    assert rows[category.id]["unit_price"] == "0.80"
    assert rows[category.id]["unit"] == "kg"

    got = client.get("/api/prices/categories", headers=H)
    rows = {r["category_id"]: r for r in got.json()["items"]}
    assert rows[category.id]["unit_price"] == "0.80"


def test_price_change_writes_log(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试铜")
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "40.00"}]}, headers=H)
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "42.50"}]}, headers=H)
    resp = client.get(f"/api/prices/changes?category_id={category.id}", headers=H)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["old_price"] == "40.00"
    assert items[0]["new_price"] == "42.50"


def test_same_price_put_is_idempotent(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试铝")
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.00"}]}, headers=H)
    client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.00"}]}, headers=H)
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
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.5"}]}, headers=H)
    rows = {r["category_id"]: r for r in resp.json()["items"]}
    assert rows[category.id]["unit_price"] == "12.50"

    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": 5}]}, headers=H)
    rows = {r["category_id"]: r for r in resp.json()["items"]}
    assert rows[category.id]["unit_price"] == "5.00"
    stored = db_connection.scalar(
        select(PriceItem.unit_price)
        .join(PriceList, PriceItem.price_list_id == PriceList.id)
        .where(PriceList.effective_date == date.today().isoformat(), PriceItem.category_id == category.id)
    )
    assert stored == Decimal("5.00")


def _make_price_list_on(db: Session, effective_date: str, entries: list[tuple[Category, str]]) -> None:
    price_list = PriceList(effective_date=effective_date)
    db.add(price_list)
    db.flush()
    for category, price in entries:
        db.add(PriceItem(
            price_list_id=price_list.id,
            category_id=category.id,
            unit_price=Decimal(price),
            unit="kg",
        ))
    db.flush()


def test_cross_day_first_adjust_keeps_other_prices(client, db_connection):
    """昨天有价目，今天首次调价只改一行：其他品类价格必须保留，且本次调价要记日志。"""
    from datetime import timedelta

    _clear_prices(db_connection)
    paper = _make_category(db_connection, "测试纸板2")
    copper = _make_category(db_connection, "测试铜2")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _make_price_list_on(db_connection, yesterday, [(paper, "10.00"), (copper, "20.00")])

    resp = client.put("/api/prices/today", json={"items": [{"category_id": paper.id, "unit_price": "11.00"}]}, headers=H)
    assert resp.status_code == 200

    today_resp = client.get("/api/prices/today").json()
    by_id = {i["category_id"]: i for i in today_resp["items"]}
    assert len(today_resp["items"]) == 2, "跨天首次调价不得丢失其他品类价目"
    assert by_id[copper.id]["unit_price"] == "20.00"
    assert by_id[paper.id]["unit_price"] == "11.00"

    changes = client.get(f"/api/prices/changes?category_id={paper.id}", headers=H).json()["items"]
    assert len(changes) == 1
    assert changes[0]["old_price"] == "10.00"
    assert changes[0]["new_price"] == "11.00"


def test_empty_put_does_not_create_list(client, db_connection):
    """空 items 的 PUT 不得创建空当天价目（会屏蔽历史回退）。"""
    from datetime import timedelta

    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试废铁2")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _make_price_list_on(db_connection, yesterday, [(category, "1.50")])

    resp = client.put("/api/prices/today", json={"items": []}, headers=H)
    assert resp.status_code == 200
    today_lists = db_connection.scalar(
        select(func.count()).select_from(PriceList).where(PriceList.effective_date == date.today().isoformat())
    )
    assert today_lists == 0
    assert len(client.get("/api/prices/today").json()["items"]) == 1


def test_reject_over_precision_and_negative(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试报纸2")
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "12.345"}]}, headers=H)
    assert resp.status_code == 422
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "-1"}]}, headers=H)
    assert resp.status_code == 422
    resp = client.put("/api/prices/today", json={"items": [{"category_id": category.id, "unit_price": "999999999.99"}]}, headers=H)
    assert resp.status_code == 422


def test_reject_duplicate_category_in_batch(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试塑料膜2")
    resp = client.put("/api/prices/today", json={"items": [
        {"category_id": category.id, "unit_price": "0.50"},
        {"category_id": category.id, "unit_price": "0.60"},
    ]}, headers=H)
    assert resp.status_code == 422


def test_price_item_unique_per_list_and_category(db_connection):
    """同一价目表同一品类只允许一条 PriceItem（DB 约束兜底并发）。"""
    import pytest
    from sqlalchemy.exc import IntegrityError

    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试塑料瓶2")
    price_list = PriceList(effective_date="2099-01-01")
    db_connection.add(price_list)
    db_connection.flush()
    db_connection.add(PriceItem(price_list_id=price_list.id, category_id=category.id, unit_price=Decimal("1.00"), unit="kg"))
    db_connection.flush()
    db_connection.add(PriceItem(price_list_id=price_list.id, category_id=category.id, unit_price=Decimal("2.00"), unit="kg"))
    with pytest.raises(IntegrityError):
        db_connection.flush()


def test_categories_carry_prev_price_and_publish_state(client, db_connection):
    """categories 返回昨日价与发布状态：今日价目存在则 published=true，prev_price 取昨日（或更早最近）价。"""
    from datetime import timedelta

    _clear_prices(db_connection)
    paper = _make_category(db_connection, "测试黄板纸")
    iron = _make_category(db_connection, "测试废铁3")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    today = date.today().isoformat()
    _make_price_list_on(db_connection, yesterday, [(paper, "1.10"), (iron, "1.70")])
    _make_price_list_on(db_connection, today, [(paper, "1.20"), (iron, "1.70")])

    resp = client.get("/api/prices/categories", headers=H)
    body = resp.json()
    assert body["published"] is True
    assert body["date"] == today
    rows = {r["category_id"]: r for r in body["items"]}
    assert rows[paper.id]["unit_price"] == "1.20"
    assert rows[paper.id]["prev_price"] == "1.10"
    assert rows[iron.id]["prev_price"] == "1.70"


def test_categories_unpublished_when_no_today_list(client, db_connection):
    """今日价目未发布：published=false，unit_price 回退昨日且 prev_price 相同（涨跌为平）。"""
    from datetime import timedelta

    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试书本纸")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _make_price_list_on(db_connection, yesterday, [(category, "1.40")])

    body = client.get("/api/prices/categories", headers=H).json()
    assert body["published"] is False
    rows = {r["category_id"]: r for r in body["items"]}
    assert rows[category.id]["unit_price"] == "1.40"
    assert rows[category.id]["prev_price"] == "1.40"


def test_publish_materializes_today_idempotently(client, db_connection):
    """发布把最近历史价目物化为今日完整副本；重复发布幂等；发布后 published=true。"""
    from datetime import timedelta

    _clear_prices(db_connection)
    paper = _make_category(db_connection, "测试报纸4")
    copper = _make_category(db_connection, "测试紫铜")
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _make_price_list_on(db_connection, yesterday, [(paper, "1.60"), (copper, "58.00")])

    assert client.get("/api/prices/categories", headers=H).json()["published"] is False
    resp = client.post("/api/prices/today/publish", headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert body["published"] is True
    rows = {r["category_id"]: r for r in body["items"]}
    assert rows[paper.id]["unit_price"] == "1.60"
    assert rows[copper.id]["unit_price"] == "58.00"

    # 幂等：再次发布不新建价目、不产生调价日志
    assert client.post("/api/prices/today/publish", headers=H).status_code == 200
    today_lists = db_connection.scalar(
        select(func.count()).select_from(PriceList).where(PriceList.effective_date == date.today().isoformat())
    )
    assert today_lists == 1
    assert db_connection.scalar(select(func.count()).select_from(PriceChangeLog)) == 0
    # 发布本身不是调价，不得伪造调价记录
    assert client.get("/api/prices/changes", headers=H).json()["items"] == []


def test_publish_requires_token(client):
    assert client.post("/api/prices/today/publish").status_code == 401


def test_changes_without_category_lists_all_with_names(client, db_connection):
    """调价记录不带 category_id 时返回全部品类最近记录（新→旧），带品类名。"""
    _clear_prices(db_connection)
    paper = _make_category(db_connection, "测试纸板5")
    copper = _make_category(db_connection, "测试铜5")
    client.put("/api/prices/today", json={"items": [{"category_id": paper.id, "unit_price": "1.00"}]}, headers=H)
    client.put("/api/prices/today", json={"items": [{"category_id": paper.id, "unit_price": "1.20"}]}, headers=H)
    client.put("/api/prices/today", json={"items": [{"category_id": copper.id, "unit_price": "58.00"}]}, headers=H)
    client.put("/api/prices/today", json={"items": [{"category_id": copper.id, "unit_price": "60.00"}]}, headers=H)

    resp = client.get("/api/prices/changes", headers=H)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2
    assert items[0]["category_name"] == "测试铜5"
    assert items[0]["old_price"] == "58.00"
    assert items[0]["new_price"] == "60.00"
    assert items[1]["category_name"] == "测试纸板5"


def test_admin_endpoints_require_token(client, db_connection):
    _clear_prices(db_connection)
    category = _make_category(db_connection, "测试报纸3")
    body = {"items": [{"category_id": category.id, "unit_price": "1.00"}]}
    assert client.put("/api/prices/today", json=body).status_code == 401
    assert client.put("/api/prices/today", json=body, headers={"X-Admin-Token": "wrong"}).status_code == 401
    assert client.get("/api/prices/categories").status_code == 401
    assert client.get(f"/api/prices/changes?category_id={category.id}").status_code == 401
    # 公开读接口不需要令牌
    assert client.get("/api/prices/today").status_code == 200
