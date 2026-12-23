import re
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Category,
    InventoryFlow,
    Order,
    OrderItem,
    PriceChangeLog,
    PriceItem,
    PriceList,
    Settlement,
    User,
)

OPENID = "test-openid-alice"
H = {"Authorization": "Bearer mock-" + OPENID}


def _future_slot_kwargs() -> dict:
    from datetime import datetime
    now = datetime.now()
    for label, hour in (("09:00–12:00", 9), ("14:00–17:00", 14), ("18:00–20:00", 18)):
        if now.hour < hour:
            return {"slot_date": date.today().isoformat(), "time_slot": label}
    return {"slot_date": (date.today() + timedelta(days=1)).isoformat(), "time_slot": "09:00–12:00"}


def _clear(db: Session) -> None:
    db.execute(delete(InventoryFlow))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.execute(delete(User).where(User.openid.like("test-openid-%")))
    db.execute(delete(PriceChangeLog))
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def _make_priced_category(
    db: Session,
    name: str,
    price: str,
    pricing_type: str = "weight",
    on: date | None = None,
) -> Category:
    parent = Category(name=f"测试下单大类-{name}", pricing_type="weight")
    db.add(parent)
    db.flush()
    category = Category(name=name, parent_id=parent.id, pricing_type=pricing_type)
    db.add(category)
    db.flush()
    day = (on or date.today()).isoformat()
    price_list = db.scalar(select(PriceList).where(PriceList.effective_date == day))
    if price_list is None:
        price_list = PriceList(effective_date=day)
        db.add(price_list)
        db.flush()
    db.add(PriceItem(
        price_list_id=price_list.id,
        category_id=category.id,
        unit_price=Decimal(price),
        unit="台" if pricing_type == "unit" else "kg",
    ))
    db.flush()
    return category


def _make_unpriced_category(db: Session, name: str) -> Category:
    parent = Category(name=f"测试下单大类-{name}", pricing_type="weight")
    db.add(parent)
    db.flush()
    category = Category(name=name, parent_id=parent.id, pricing_type="weight")
    db.add(category)
    db.flush()
    return category


def test_create_pickup_order_snapshots_today_price(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "下单纸板", "0.80")
    ac = _make_priced_category(db_connection, "下单旧空调", "150.00", pricing_type="unit")

    resp = client.post("/api/orders", headers=H, json={
        "type": "pickup",
        **_future_slot_kwargs(),
        "contact_phone": "13800003721",
        "address": "青山区 建设一路 128 号 3 栋 502 · 陈女士",
        "items": [
            {"category_id": paper.id, "weight": "12.5"},
            {"category_id": ac.id, "quantity": 1},
        ],
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert re.match(r"^R\d{8}-\d{4,}$", body["order_no"])  # :04d 是最小宽度，id≥10000 时为 5 位
    assert body["type"] == "pickup"
    assert body["status"] == "pending"
    assert body["time_slot"] in ("09:00–12:00", "14:00–17:00", "18:00–20:00")
    assert body["address"].startswith("青山区")

    items = {i["category_id"]: i for i in body["items"]}
    p = items[paper.id]
    assert p["pricing_type"] == "weight"
    assert p["weight"] == "12.50"
    assert p["quantity"] is None
    assert p["unit_price"] == "0.80"
    assert p["amount"] == "10.00"
    assert p["unit"] == "kg"
    a = items[ac.id]
    assert a["pricing_type"] == "unit"
    assert a["quantity"] == 1
    assert a["weight"] is None
    assert a["amount"] == "150.00"
    assert a["unit"] == "台"
    assert body["total_estimated"] == "160.00"

    # 用户按 openid 落库（0.14.0：认证身份 = mock- 前缀 + 原 openid）
    assert db_connection.scalar(
        select(func.count()).select_from(User).where(User.openid == f"mock-{OPENID}")
    ) == 1


def test_create_dropoff_order_without_address(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "下单报纸", "1.00")
    resp = client.post("/api/orders", headers=H, json={
        "type": "dropoff",
        "items": [{"category_id": paper.id, "weight": "3"}],
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["type"] == "dropoff"
    assert body["status"] == "pending"
    assert body["time_slot"] is None
    assert body["address"] is None


def test_price_snapshot_falls_back_to_latest_list(client, db_connection):
    """无今日价目时，快照必须取回退的最近历史价（与 /api/prices/today 同源）。"""
    _clear(db_connection)
    yesterday = date.today() - timedelta(days=1)
    paper = _make_priced_category(db_connection, "下单旧报纸", "0.90", on=yesterday)
    resp = client.post("/api/orders", headers=H, json={
        "type": "dropoff",
        "items": [{"category_id": paper.id, "weight": "2"}],
    })
    assert resp.status_code == 200, resp.text
    item = resp.json()["items"][0]
    assert item["unit_price"] == "0.90"
    assert item["amount"] == "1.80"


def test_unpriced_category_rejected(client, db_connection):
    _clear(db_connection)
    category = _make_unpriced_category(db_connection, "下单无价品")
    resp = client.post("/api/orders", headers=H, json={
        "type": "dropoff",
        "items": [{"category_id": category.id, "weight": "1"}],
    })
    assert resp.status_code == 422
    assert "暂未定价" in resp.json()["detail"]
    assert db_connection.scalar(select(func.count()).select_from(Order)) == 0


def test_validation_errors(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "下单硬纸板", "0.80")
    ac = _make_priced_category(db_connection, "下单旧冰箱", "80.00", pricing_type="unit")

    def post(payload):
        return client.post("/api/orders", headers=H, json=payload)

    base = {"type": "dropoff"}
    # 空明细
    assert post({**base, "items": []}).status_code == 422
    # 估重必须为正
    assert post({**base, "items": [{"category_id": paper.id, "weight": "0"}]}).status_code == 422
    assert post({**base, "items": [{"category_id": paper.id, "weight": "-1"}]}).status_code == 422
    # 按重品类传数量 / 缺估重 → 422
    assert post({**base, "items": [{"category_id": paper.id, "quantity": 2}]}).status_code == 422
    assert post({**base, "items": [{"category_id": paper.id}]}).status_code == 422
    # 按件品类数量必须为正整数；传估重 → 422
    assert post({**base, "items": [{"category_id": ac.id, "quantity": 0}]}).status_code == 422
    assert post({**base, "items": [{"category_id": ac.id, "quantity": 1.5}]}).status_code == 422
    assert post({**base, "items": [{"category_id": ac.id, "weight": "2"}]}).status_code == 422
    # 未知品类 → 404
    assert post({**base, "items": [{"category_id": 999999, "weight": "1"}]}).status_code == 404
    # 同品类重复 → 422
    assert post({**base, "items": [
        {"category_id": paper.id, "weight": "1"},
        {"category_id": paper.id, "weight": "2"},
    ]}).status_code == 422
    # 上门单缺地址或时段 → 422
    assert post({"type": "pickup", "time_slot": "今天上午 9:00–12:00",
                 "items": [{"category_id": paper.id, "weight": "1"}]}).status_code == 422
    assert post({"type": "pickup", "address": "某地",
                 "items": [{"category_id": paper.id, "weight": "1"}]}).status_code == 422
    # 非法类型 → 422
    assert post({"type": "carrier", "items": [{"category_id": paper.id, "weight": "1"}]}).status_code == 422


def test_requires_openid(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "下单匿名纸", "0.80")
    resp = client.post("/api/orders", json={
        "type": "dropoff",
        "items": [{"category_id": paper.id, "weight": "1"}],
    })
    assert resp.status_code == 401


def test_amount_overflow_rejected(client, db_connection):
    """行金额超出 Numeric(10,2) 时返回 422，而不是数据库溢出 500。"""
    _clear(db_connection)
    copper = _make_priced_category(db_connection, "溢出测试铜", "40.00")
    resp = client.post("/api/orders", headers=H, json={
        "type": "dropoff",
        "items": [{"category_id": copper.id, "weight": "9999999.99"}],
    })
    assert resp.status_code == 422, resp.text
    assert db_connection.scalar(select(func.count(Order.id))) == 0


def test_pickup_blank_address_rejected(client, db_connection):
    """纯空白地址/时段视为未填写。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "空白地址纸", "0.80")
    resp = client.post("/api/orders", headers=H, json={
        "type": "pickup",
        "address": "   ",
        "time_slot": "今天下午 14:00–17:00",
        "items": [{"category_id": paper.id, "weight": "1"}],
    })
    assert resp.status_code == 422, resp.text
