from datetime import date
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
    Sale,
    Settlement,
    User,
)

ADMIN = {"X-Admin-Token": "test-admin-token"}
USER = {"Authorization": "Bearer mock-test-openid-sale"}


def _clear(db: Session) -> None:
    db.execute(delete(InventoryFlow))
    db.execute(delete(Settlement))
    db.execute(delete(Sale))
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
    parent = Category(name=f"测试卖货大类-{name}", pricing_type=pricing_type)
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


def _settle_in(client, category_id, weight=None, quantity=None) -> None:
    """经结算接口造一笔入库流水（也造出结余）。"""
    item = {"category_id": category_id}
    if weight is not None:
        item["weight"] = weight
    if quantity is not None:
        item["quantity"] = quantity
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [item], "method": "cash",
    })
    assert resp.status_code == 200, resp.text


def test_create_sale(client, db_connection):
    _clear(db_connection)
    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "1850.00",
        "memo": "卖给下游打包站（黄板纸 1.2 吨）",
        "method": "wechat_transfer",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["amount"] == "1850.00"
    assert body["memo"].startswith("卖给下游")
    assert body["method"] == "wechat_transfer"
    assert body["created_at"]
    assert db_connection.scalar(select(func.count(Sale.id))) == 1


def test_sale_validation(client, db_connection):
    _clear(db_connection)
    base = {"amount": "10.00", "memo": "卖货", "method": "cash"}
    for bad_amount in ("0", "-1", "1.005", "100000000.00"):
        resp = client.post("/api/sales", headers=ADMIN, json={**base, "amount": bad_amount})
        assert resp.status_code == 422, f"amount={bad_amount} 必须 422: {resp.text}"
    assert client.post("/api/sales", headers=ADMIN, json={**base, "memo": "   "}).status_code == 422
    assert client.post("/api/sales", headers=ADMIN, json={**base, "method": "alipay"}).status_code == 422
    # 非有限 JSON 数字（1e400 → inf）稳定 422 而非 500
    resp = client.post("/api/sales", headers={**ADMIN, "Content-Type": "application/json"},
                       content=b'{"amount": 1e400, "memo": "x", "method": "cash"}')
    assert resp.status_code == 422, resp.text
    assert client.post("/api/sales", json=base).status_code == 401
    assert db_connection.scalar(select(func.count(Sale.id))) == 0


# ---------- 卖货出库（0.11.0） ----------


def test_sale_with_weight_category_writes_outbound_flow(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "出库纸板", "0.80")
    _settle_in(client, paper.id, weight="5")  # 结余 5 kg

    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "120.00",
        "memo": "打包站拉走黄板纸",
        "method": "wechat_transfer",
        "category_id": paper.id,
        "weight": "3.5",
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["amount"] == "120.00"
    flow = db_connection.scalar(select(InventoryFlow).where(InventoryFlow.direction == "out"))
    assert flow.category_id == paper.id
    assert flow.weight == Decimal("3.50")
    assert flow.quantity is None
    assert flow.settlement_id is None
    assert "打包站拉走黄板纸" in flow.note


def test_sale_with_unit_category(client, db_connection):
    _clear(db_connection)
    ac = _make_priced_category(db_connection, "出库空调", "150.00", pricing_type="unit")
    _settle_in(client, ac.id, quantity=2)  # 结余 2 台

    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "300.00",
        "memo": "旧空调两台批发",
        "method": "cash",
        "category_id": ac.id,
        "quantity": 2,
    })
    assert resp.status_code == 200, resp.text
    flow = db_connection.scalar(select(InventoryFlow).where(InventoryFlow.direction == "out"))
    assert flow.quantity == 2
    assert flow.weight is None


def test_sale_without_category_writes_no_flow(client, db_connection):
    _clear(db_connection)
    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "100.00", "memo": "纯记账卖货", "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    assert db_connection.scalar(select(func.count(InventoryFlow.id))) == 0


def test_sale_category_validation(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "校验纸板", "0.80")
    ac = _make_priced_category(db_connection, "校验空调", "150.00", pricing_type="unit")
    parent = Category(name="测试卖货大类-孤大类", pricing_type="weight")
    db_connection.add(parent)
    db_connection.flush()

    base = {"amount": "10.00", "memo": "校验", "method": "cash"}
    # 品类不存在 / 大类 → 404
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "category_id": 999999, "weight": "1",
    }).status_code == 404
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "category_id": parent.id, "weight": "1",
    }).status_code == 404
    # 计价方式与 weight/quantity 错配 → 422
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "category_id": paper.id, "quantity": 1,
    }).status_code == 422
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "category_id": ac.id, "weight": "1",
    }).status_code == 422
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "category_id": paper.id,
    }).status_code == 422
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "category_id": paper.id, "weight": "0",
    }).status_code == 422
    # 填了计量却不挂品类 → 422（防静默只记收入不减库存，对抗审查 0.11.0）
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "weight": "3.00",
    }).status_code == 422
    assert client.post("/api/sales", headers=ADMIN, json={
        **base, "quantity": 2,
    }).status_code == 422
    assert db_connection.scalar(select(func.count(Sale.id))) == 0
    assert db_connection.scalar(select(func.count(InventoryFlow.id))) == 0


def test_sale_over_balance_422(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "超卖纸板", "0.80")
    _settle_in(client, paper.id, weight="2")  # 结余 2 kg

    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "10.00",
        "memo": "超出结余的出库",
        "method": "cash",
        "category_id": paper.id,
        "weight": "2.01",
    })
    assert resp.status_code == 422, resp.text
    assert "结余" in resp.json()["detail"]
    assert db_connection.scalar(select(func.count(Sale.id))) == 0, "422 不落 Sale"
    assert db_connection.scalar(select(func.count(InventoryFlow.id))) == 1, "422 不落出库流水（仅结算那笔 in）"


def test_sale_exact_balance_ok(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "恰好纸板", "0.80")
    _settle_in(client, paper.id, weight="2")

    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "10.00", "memo": "恰好出清", "method": "cash",
        "category_id": paper.id, "weight": "2",
    })
    assert resp.status_code == 200, resp.text
    body = client.get("/api/inventory", headers=ADMIN).json()
    row = next(i for i in body["items"] if i["category_id"] == paper.id)
    assert row["total_weight"] == "0.00", "净结余归零"


def test_sale_outbound_appears_in_inventory_recent(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "_recent纸板", "0.80")
    _settle_in(client, paper.id, weight="5")
    assert client.post("/api/sales", headers=ADMIN, json={
        "amount": "10.00", "memo": "recent 出库", "method": "cash",
        "category_id": paper.id, "weight": "1",
    }).status_code == 200
    body = client.get("/api/inventory", headers=ADMIN).json()
    assert body["recent"][0]["direction"] == "out"
    assert body["recent"][0]["weight"] == "1.00"
