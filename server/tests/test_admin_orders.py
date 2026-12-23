from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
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

ADMIN = {"X-Admin-Token": "test-admin-token"}
USER = {"Authorization": "Bearer mock-test-openid-board"}


def _future_slot_kwargs() -> dict:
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
) -> Category:
    parent = Category(name=f"测试看板大类-{name}", pricing_type=pricing_type)
    db.add(parent)
    db.flush()
    category = Category(name=name, parent_id=parent.id, pricing_type=pricing_type)
    db.add(category)
    db.flush()
    day = date.today().isoformat()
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


def _create_order(client, category_id, weight="12.50", **extra):
    payload = {"type": "dropoff", "items": [{"category_id": category_id, "weight": weight}]}
    payload.update(extra)
    resp = client.post("/api/orders", headers=USER, json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _set_status(db: Session, order_id: int, status: str) -> None:
    order = db.get(Order, order_id)
    order.status = status
    db.flush()


def test_board_requires_admin_token(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/admin/orders/board").status_code == 401
    assert client.post("/api/admin/orders/1/accept").status_code == 401
    assert client.put("/api/admin/orders/1/slot", json={"time_slot": "x"}).status_code == 401


def test_board_groups_and_excludes_cancelled(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "看板纸板", "0.80")
    ac = _make_priced_category(db_connection, "看板空调", "150.00", pricing_type="unit")

    pending = _create_order(client, paper.id)  # 12.50kg × 0.80 = 10.00
    # 按件单（上门）
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup",
        "address": "翠湖苑 3 栋 502",
        "contact_phone": "13800009999",
        **_future_slot_kwargs(),
        "items": [{"category_id": ac.id, "quantity": 1}],
    })
    assert resp.status_code == 200, resp.text
    accepted = resp.json()
    done = _create_order(client, paper.id, weight="5")
    cancelled = _create_order(client, paper.id, weight="1")

    _set_status(db_connection, accepted["id"], "accepted")
    _set_status(db_connection, done["id"], "done")
    _set_status(db_connection, cancelled["id"], "cancelled")
    db_connection.add(Settlement(order_id=done["id"], method="cash", amount=Decimal("4.00")))
    db_connection.flush()

    body = client.get("/api/admin/orders/board", headers=ADMIN).json()
    pending_ids = [o["id"] for o in body["pending"]]
    accepted_ids = [o["id"] for o in body["accepted"]]
    done_ids = [o["id"] for o in body["done_today"]]
    assert pending_ids == [pending["id"]]
    assert accepted_ids == [accepted["id"]]
    assert done_ids == [done["id"]]
    all_ids = pending_ids + accepted_ids + done_ids
    assert cancelled["id"] not in all_ids, "已取消单不出现在任何列"

    p = body["pending"][0]
    assert p["summary"] == "看板纸板 12.5kg", "估重去尾零"
    assert p["total_estimated"] == "10.00"
    a = body["accepted"][0]
    assert a["summary"] == "看板空调 ×1"
    assert a["address"] == "翠湖苑 3 栋 502"
    assert a["time_slot"] in ("09:00–12:00", "14:00–17:00", "18:00–20:00")
    assert a["items"][0]["category_name"] == "看板空调", "卡片带明细供结算台预载"

    assert body["today_settled_count"] == 1
    assert body["today_settled_total"] == "4.00"
    assert body["done_today"][0]["settled_amount"] == "4.00", "已完成卡显示实付"


def test_board_done_today_excludes_yesterday_settlement(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "昨日纸板", "0.80")
    old = _create_order(client, paper.id, weight="5")
    _set_status(db_connection, old["id"], "done")
    db_connection.add(Settlement(
        order_id=old["id"], method="cash", amount=Decimal("4.00"),
        created_at=datetime.now() - timedelta(days=1),
    ))
    db_connection.flush()

    body = client.get("/api/admin/orders/board", headers=ADMIN).json()
    assert old["id"] not in [o["id"] for o in body["done_today"]]
    assert body["today_settled_count"] == 0
    assert body["today_settled_total"] == "0.00"


def test_accept_pending_then_conflict(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "接单纸板", "0.80")
    order = _create_order(client, paper.id)

    resp = client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "accepted"

    assert client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN).status_code == 409

    other = _create_order(client, paper.id)
    _set_status(db_connection, other["id"], "cancelled")
    assert client.post(f"/api/admin/orders/{other['id']}/accept", headers=ADMIN).status_code == 409
    assert client.post("/api/admin/orders/999999/accept", headers=ADMIN).status_code == 404


def test_board_excludes_settled_from_live_columns(client, db_connection):
    """看板查询竞态：live 读取后结算才提交时，同一单不得同时出现在 live 列与 done 列。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "竞态纸板", "0.80")
    order = _create_order(client, paper.id)
    _set_status(db_connection, order["id"], "accepted")
    # 模拟竞态终态：状态尚为 accepted 但今日已有结算行
    db_connection.add(Settlement(order_id=order["id"], method="cash", amount=Decimal("4.00")))
    db_connection.flush()

    body = client.get("/api/admin/orders/board", headers=ADMIN).json()
    assert order["id"] not in [o["id"] for o in body["accepted"]]
    assert order["id"] in [o["id"] for o in body["done_today"]]


def test_admin_cancel_pending_and_accepted(client, db_connection):
    """spec L74：现场拒收发生在接单后，取消须覆盖 pending 与 accepted；已完结 409。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "取消纸板", "0.80")
    order = _create_order(client, paper.id)
    resp = client.post(f"/api/admin/orders/{order['id']}/cancel", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "cancelled"

    accepted = _create_order(client, paper.id)
    _set_status(db_connection, accepted["id"], "accepted")
    resp = client.post(f"/api/admin/orders/{accepted['id']}/cancel", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "cancelled"

    done = _create_order(client, paper.id)
    _set_status(db_connection, done["id"], "done")
    assert client.post(f"/api/admin/orders/{done['id']}/cancel", headers=ADMIN).status_code == 409
    assert client.post(f"/api/admin/orders/{order['id']}/cancel", headers=ADMIN).status_code == 409


def test_reslot_updates_and_rejects_done(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "改期纸板", "0.80")
    order = _create_order(client, paper.id)

    resp = client.put(f"/api/admin/orders/{order['id']}/slot", headers=ADMIN,
                      json={"time_slot": "明天上午 9:00–12:00"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["time_slot"] == "明天上午 9:00–12:00"

    assert client.put(f"/api/admin/orders/{order['id']}/slot", headers=ADMIN,
                      json={"time_slot": "   "}).status_code == 422

    _set_status(db_connection, order["id"], "done")
    assert client.put(f"/api/admin/orders/{order['id']}/slot", headers=ADMIN,
                      json={"time_slot": "明天下午 14:00–17:00"}).status_code == 409


def test_admin_order_detail_for_preload(client, db_connection):
    """结算台预载：管理端单查（任意状态），他人无关；不存在 404。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "预载纸板", "0.80")
    order = _create_order(client, paper.id)
    resp = client.get(f"/api/admin/orders/{order['id']}", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["summary"] == "预载纸板 12.5kg"
    assert body["items"][0]["weight"] == "12.50"
    assert client.get("/api/admin/orders/999999", headers=ADMIN).status_code == 404
