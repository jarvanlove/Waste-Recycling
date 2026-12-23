from datetime import date, datetime, timedelta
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

ADMIN = {"X-Admin-Token": "test-admin-token"}
USER = {"Authorization": "Bearer mock-test-openid-settle"}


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
    parent = Category(name=f"测试结算大类-{name}", pricing_type=pricing_type)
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


def _accepted_order(client, db: Session, category_id, weight="10") -> dict:
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup",
        "address": "翠湖苑 3 栋 502",
        "time_slot": "明天上午 9:00–12:00",
        "contact_phone": "13800009999",
        "items": [{"category_id": category_id, "weight": weight}],
    })
    assert resp.status_code == 200, resp.text
    order = resp.json()
    resp = client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    return order


def test_settle_requires_admin(client, db_connection):
    _clear(db_connection)
    assert client.post("/api/settlements", json={
        "items": [{"category_id": 1, "weight": "1"}], "method": "cash",
    }).status_code == 401
    assert client.get("/api/settlements/today").status_code == 401


def test_walkin_settlement_creates_done_order(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "到店纸板", "0.80")
    ac = _make_priced_category(db_connection, "到店空调", "150.00", pricing_type="unit")

    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [
            {"category_id": paper.id, "weight": "5.55"},   # 0.80×5.55=4.44
            {"category_id": ac.id, "quantity": 1},          # 150.00
        ],
        "method": "wechat_transfer",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["amount"] == "154.44"
    assert body["method"] == "wechat_transfer"
    assert body["order_no"].startswith("R")

    order = db_connection.get(Order, body["order_id"])
    assert order.type == "walkin"
    assert order.status == "done"
    assert order.user_id is None
    settlement = db_connection.scalar(select(Settlement).where(Settlement.order_id == order.id))
    assert settlement.amount == Decimal("154.44")


def test_walkin_order_not_in_any_mine(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "散客纸板", "0.80")
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "1"}], "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    mine = client.get("/api/orders/mine", headers=USER).json()
    assert mine["items"] == [], "walk-in 单不属于任何小程序用户"


def test_complete_accepted_order_replaces_items(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "完成纸板", "0.80")
    news = _make_priced_category(db_connection, "完成报纸", "1.00")
    order = _accepted_order(client, db_connection, paper.id, weight="10")  # 预估 8.00

    # 实际称重：纸板 9.5kg + 加称报纸 2kg
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"],
        "items": [
            {"category_id": paper.id, "weight": "9.5"},
            {"category_id": news.id, "weight": "2"},
        ],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["amount"] == "9.60"  # 7.60 + 2.00

    db_order = db_connection.get(Order, order["id"])
    assert db_order.status == "done"
    items = db_connection.scalars(select(OrderItem).where(OrderItem.order_id == order["id"])).all()
    assert len(items) == 2, "明细被实际称重整体替换"

    # 小程序视角：实付与结算方式可见
    mine_detail = client.get(f"/api/orders/{order['id']}", headers=USER).json()
    assert mine_detail["status"] == "done"
    assert mine_detail["settled_amount"] == "9.60"
    assert mine_detail["settle_method"] == "cash"


def test_complete_rejects_non_accepted(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "状态纸板", "0.80")
    pending = client.post("/api/orders", headers=USER, json={
        "type": "dropoff", "items": [{"category_id": paper.id, "weight": "1"}],
    }).json()
    for status in ("pending", "done", "cancelled"):
        order = db_connection.get(Order, pending["id"])
        order.status = status
        db_connection.flush()
        resp = client.post("/api/settlements", headers=ADMIN, json={
            "order_id": pending["id"],
            "items": [{"category_id": paper.id, "weight": "1"}],
            "method": "cash",
        })
        assert resp.status_code == 409, f"{status} 单必须 409: {resp.text}"
    assert client.post("/api/settlements", headers=ADMIN, json={
        "order_id": 999999,
        "items": [{"category_id": paper.id, "weight": "1"}],
        "method": "cash",
    }).status_code == 404


def test_unit_price_override_and_guards(client, db_connection):
    _clear(db_connection)
    copper = _make_priced_category(db_connection, "手改铜", "40.00")

    # 手改单价生效（不写价目表）
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": copper.id, "weight": "2", "unit_price": "38.50"}],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["amount"] == "77.00"

    # 0 / 负单价 422
    for bad in ("0", "-1"):
        assert client.post("/api/settlements", headers=ADMIN, json={
            "items": [{"category_id": copper.id, "weight": "2", "unit_price": bad}],
            "method": "cash",
        }).status_code == 422

    # 行金额溢出 422
    assert client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": copper.id, "weight": "9999999.99"}],
        "method": "cash",
    }).status_code == 422

    # 未定价且未手填单价 422
    bare_parent = Category(name="测试结算大类-未定价", pricing_type="weight")
    db_connection.add(bare_parent)
    db_connection.flush()
    bare = Category(name="未定价料", parent_id=bare_parent.id, pricing_type="weight")
    db_connection.add(bare)
    db_connection.flush()
    assert client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": bare.id, "weight": "1"}],
        "method": "cash",
    }).status_code == 422


def test_settlement_total_overflow_rejected(client, db_connection):
    """各行均未超上限但合计超出 Numeric(10,2) 时返回 422，而不是 commit 时 500。"""
    _clear(db_connection)
    copper = _make_priced_category(db_connection, "合计溢出铜", "40.00")
    iron = _make_priced_category(db_connection, "合计溢出铁", "2.00")
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [
            {"category_id": copper.id, "weight": "10", "unit_price": "9999999.99"},  # 99,999,999.90
            {"category_id": iron.id, "weight": "10", "unit_price": "9999999.99"},    # 99,999,999.90
        ],
        "method": "cash",
    })
    assert resp.status_code == 422, resp.text
    assert db_connection.scalar(select(func.count(Settlement.id))) == 0
    assert db_connection.scalar(select(func.count(Order.id))) == 0


def test_today_summary_excludes_yesterday(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "摘要纸板", "0.80")
    client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "5"}], "method": "cash",
    })
    db_connection.add(Settlement(
        order_id=None, method="cash", amount=Decimal("100.00"),
        created_at=datetime.now() - timedelta(days=1),
    ))
    db_connection.flush()

    body = client.get("/api/settlements/today", headers=ADMIN).json()
    assert body["count"] == 1
    assert body["total"] == "4.00"


# ---------- 结算幂等键（0.11.0） ----------


def test_walkin_idempotent_retry_returns_same(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "幂等纸板", "0.80")
    body = {
        "items": [{"category_id": paper.id, "weight": "5"}],
        "method": "cash",
        "idempotency_key": "k-walkin-retry",
    }
    first = client.post("/api/settlements", headers=ADMIN, json=body)
    assert first.status_code == 200, first.text
    retry = client.post("/api/settlements", headers=ADMIN, json=body)
    assert retry.status_code == 200, retry.text
    assert retry.json() == first.json(), "重放返回原结算结果"
    assert db_connection.scalar(select(func.count(Settlement.id))) == 1
    assert db_connection.scalar(select(func.count(Order.id))) == 1


def test_pickup_idempotent_retry_not_409(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "幂等上门纸板", "0.80")
    order = _accepted_order(client, db_connection, paper.id, weight="10")
    body = {
        "order_id": order["id"],
        "items": [{"category_id": paper.id, "weight": "9.5"}],
        "method": "wechat_transfer",
        "idempotency_key": "k-pickup-retry",
    }
    first = client.post("/api/settlements", headers=ADMIN, json=body)
    assert first.status_code == 200, first.text
    retry = client.post("/api/settlements", headers=ADMIN, json=body)
    assert retry.status_code == 200, retry.text
    assert retry.json() == first.json(), "网络重试应重放原成功结果而非 409"
    assert db_connection.get(Order, order["id"]).status == "done"
    assert db_connection.scalar(select(func.count(Settlement.id))) == 1
    assert db_connection.scalar(
        select(func.count(InventoryFlow.id))
    ) == 1, "重放不重复入库"


def test_no_key_two_walkins_both_created(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "无键纸板", "0.80")
    body = {"items": [{"category_id": paper.id, "weight": "1"}], "method": "cash"}
    for _ in range(2):
        assert client.post("/api/settlements", headers=ADMIN, json=body).status_code == 200
    assert db_connection.scalar(select(func.count(Settlement.id))) == 2, "无 key 保持旧行为"


def test_idempotency_key_stripped_and_capped(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "键格式纸板", "0.80")
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "1"}],
        "method": "cash",
        "idempotency_key": "  padded-key  ",
    })
    assert resp.status_code == 200, resp.text
    stored = db_connection.scalar(select(Settlement.idempotency_key))
    assert stored == "padded-key"

    assert client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "1"}],
        "method": "cash",
        "idempotency_key": "x" * 65,
    }).status_code == 422

    # NUL 字符按 422 拒绝（否则 psycopg 适配器抛 DataError → 500）
    assert client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "1"}],
        "method": "cash",
        "idempotency_key": "a\u0000b",
    }).status_code == 422


def test_different_keys_both_succeed(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "异键纸板", "0.80")
    for key in ("k-a", "k-b"):
        resp = client.post("/api/settlements", headers=ADMIN, json={
            "items": [{"category_id": paper.id, "weight": "1"}],
            "method": "cash",
            "idempotency_key": key,
        })
        assert resp.status_code == 200, resp.text
    assert db_connection.scalar(select(func.count(Settlement.id))) == 2
