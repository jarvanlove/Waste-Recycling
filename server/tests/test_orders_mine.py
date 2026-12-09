from datetime import date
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

ALICE = {"Authorization": "Bearer mock-test-openid-alice"}
BOB = {"Authorization": "Bearer mock-test-openid-bob"}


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


def _make_priced_category(db: Session, name: str, price: str) -> Category:
    parent = Category(name=f"测试我的单大类-{name}", pricing_type="weight")
    db.add(parent)
    db.flush()
    category = Category(name=name, parent_id=parent.id, pricing_type="weight")
    db.add(category)
    db.flush()
    day = date.today().isoformat()
    price_list = db.scalar(select(PriceList).where(PriceList.effective_date == day))
    if price_list is None:
        price_list = PriceList(effective_date=day)
        db.add(price_list)
        db.flush()
    db.add(PriceItem(price_list_id=price_list.id, category_id=category.id,
                     unit_price=Decimal(price), unit="kg"))
    db.flush()
    return category


def _create(client, headers, category_id, weight="1"):
    resp = client.post("/api/orders", headers=headers, json={
        "type": "dropoff",
        "items": [{"category_id": category_id, "weight": weight}],
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_mine_returns_own_orders_newest_first(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "我的单纸板", "1.00")
    a1 = _create(client, ALICE, paper.id, "2")   # 2.00
    a2 = _create(client, ALICE, paper.id, "5")   # 5.00
    _create(client, BOB, paper.id, "9")

    resp = client.get("/api/orders/mine", headers=ALICE)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert [o["id"] for o in items] == [a2["id"], a1["id"]], "只回本人订单且倒序"
    assert items[0]["total_estimated"] == "5.00"
    assert items[1]["total_estimated"] == "2.00"

    bob_items = client.get("/api/orders/mine", headers=BOB).json()["items"]
    assert len(bob_items) == 1


def test_mine_requires_openid(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/orders/mine").status_code == 401


def test_detail_own_order_and_404_for_others(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "我的单报纸", "1.20")
    order = _create(client, ALICE, paper.id, "3")

    resp = client.get(f"/api/orders/{order['id']}", headers=ALICE)
    assert resp.status_code == 200
    body = resp.json()
    assert body["order_no"] == order["order_no"]
    assert body["items"][0]["category_name"] == "我的单报纸"
    assert body["total_estimated"] == "3.60"

    # 他人订单 → 404（不泄露存在性）
    assert client.get(f"/api/orders/{order['id']}", headers=BOB).status_code == 404
    assert client.get("/api/orders/999999", headers=ALICE).status_code == 404


def test_cancel_pending_order_and_idempotent(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "我的单废铁", "1.50")
    order = _create(client, ALICE, paper.id)

    resp = client.post(f"/api/orders/{order['id']}/cancel", headers=ALICE)
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"
    # 重复取消幂等
    again = client.post(f"/api/orders/{order['id']}/cancel", headers=ALICE)
    assert again.status_code == 200
    assert again.json()["status"] == "cancelled"


def test_cancel_rejects_non_pending_and_others(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "我的单紫铜", "58.00")
    order = _create(client, ALICE, paper.id)

    # 他人取消 → 404
    assert client.post(f"/api/orders/{order['id']}/cancel", headers=BOB).status_code == 404

    # 已接单 → 409
    db_order = db_connection.scalar(select(Order).where(Order.id == order["id"]))
    db_order.status = "accepted"
    db_connection.flush()
    resp = client.post(f"/api/orders/{order['id']}/cancel", headers=ALICE)
    assert resp.status_code == 409


def test_first_read_persists_user():
    """首访 GET 也要把建档落库：否则生产上每个请求都重复插入，且与并发首单撞唯一约束。
    夹具共用单连接无法表达跨请求持久化，故用两个独立真实会话直测依赖函数。"""
    from app.config import Settings
    from app.database import engine
    from app.deps import get_current_user

    openid = "mock-test-openid-persist"  # 0.14.0：直调也要走新签名（Bearer 解析 + 建档四件套）
    settings = Settings(
        database_url="postgresql://x:x@localhost/x",
        mock_login_enabled=True, session_secret="test-session-secret",
    )
    try:
        with Session(engine) as s1:
            get_current_user(authorization=f"Bearer {openid}", db=s1, settings=settings)
        with Session(engine) as s2:
            assert s2.scalar(select(User).where(User.openid == openid)) is not None, "首访建档未落库"
    finally:
        with Session(engine) as s3:
            s3.execute(delete(User).where(User.openid == openid))
            s3.commit()
