from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    Category,
    InventoryFlow,
    Order,
    OrderItem,
    PriceItem,
    PriceList,
)

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _create_category(client, name: str, parent_id=None, pricing_type="weight") -> dict:
    resp = client.post("/api/categories", headers=ADMIN, json={
        "name": name,
        "parent_id": parent_id,
        "pricing_type": pricing_type,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


def _make_leaf_with_price(db: Session, name: str, price: str = "1.00") -> Category:
    """造大类+叶子+当日价目（直接写库，不走 API）。"""
    parent = Category(name=f"测试品类大类-{name}", pricing_type="weight")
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
    db.add(PriceItem(
        price_list_id=price_list.id,
        category_id=category.id,
        unit_price=Decimal(price),
        unit="kg",
    ))
    db.flush()
    return category


def _item(client, items: list[dict], cid: int) -> dict:
    return next(i for i in items if i["id"] == cid)


def test_categories_require_admin(client, db_connection):
    assert client.get("/api/categories").status_code == 401
    assert client.post("/api/categories", json={"name": "x"}).status_code == 401
    assert client.put("/api/categories/1", json={"name": "x"}).status_code == 401
    assert client.delete("/api/categories/1").status_code == 401


def test_create_parent_and_leaf(client, db_connection):
    parent = _create_category(client, "测试设置大类")
    assert parent["parent_id"] is None
    assert parent["has_refs"] is False
    assert parent["child_count"] == 0

    leaf1 = _create_category(client, "测试设置叶子甲", parent_id=parent["id"])
    leaf2 = _create_category(client, "测试设置叶子乙", parent_id=parent["id"])
    assert leaf1["sort"] == leaf2["sort"] - 1  # sort 递增

    body = client.get("/api/categories", headers=ADMIN).json()
    assert _item(client, body["items"], parent["id"])["child_count"] == 2


def test_create_leaf_validations(client, db_connection):
    parent = _create_category(client, "测试校验大类")
    _create_category(client, "测试校验叶子", parent_id=parent["id"])

    # 同名同父 422
    resp = client.post("/api/categories", headers=ADMIN, json={
        "name": "测试校验叶子", "parent_id": parent["id"],
    })
    assert resp.status_code == 422
    # 大类同名（parent_id=None 撞名）
    resp = client.post("/api/categories", headers=ADMIN, json={"name": "测试校验大类"})
    assert resp.status_code == 422
    # 父不存在 404
    assert client.post("/api/categories", headers=ADMIN, json={
        "name": "孤儿叶子", "parent_id": 999999,
    }).status_code == 404
    # 三级分类 422：父是叶子
    leaf = _create_category(client, "测试校验叶子贰", parent_id=parent["id"])
    assert client.post("/api/categories", headers=ADMIN, json={
        "name": "三级品类", "parent_id": leaf["id"],
    }).status_code == 422


def test_update_rename_and_pricing_type(client, db_connection):
    parent = _create_category(client, "测试改名大类")
    leaf = _create_category(client, "测试改名单", parent_id=parent["id"])
    other = _create_category(client, "测试改名乙", parent_id=parent["id"])

    # 空 body 422
    assert client.put(f"/api/categories/{leaf['id']}", headers=ADMIN, json={}).status_code == 422
    # 不存在 404
    assert client.put("/api/categories/999999", headers=ADMIN, json={"name": "x"}).status_code == 404
    # 撞名 422
    assert client.put(f"/api/categories/{leaf['id']}", headers=ADMIN, json={
        "name": "测试改名乙",
    }).status_code == 422
    # 改名成功
    resp = client.put(f"/api/categories/{leaf['id']}", headers=ADMIN, json={"name": "测试改名单贰"})
    assert resp.status_code == 200, resp.text
    # 改计价方式成功且回读一致
    resp = client.put(f"/api/categories/{leaf['id']}", headers=ADMIN, json={"pricing_type": "unit"})
    assert resp.status_code == 200, resp.text
    body = client.get("/api/categories", headers=ADMIN).json()
    assert _item(client, body["items"], leaf["id"])["pricing_type"] == "unit"
    assert _item(client, body["items"], other["id"])["name"] == "测试改名乙"


def test_update_pricing_type_syncs_today_price_unit(client, db_connection):
    category = _make_leaf_with_price(db_connection, "测试改型同步")
    assert client.put(f"/api/categories/{category.id}", headers=ADMIN, json={
        "pricing_type": "unit",
    }).status_code == 200
    day = date.today().isoformat()
    price_list = db_connection.scalar(select(PriceList).where(PriceList.effective_date == day))
    item = db_connection.scalar(select(PriceItem).where(
        PriceItem.price_list_id == price_list.id,
        PriceItem.category_id == category.id,
    ))
    assert item.unit == "台"


def test_delete_unreferenced(client, db_connection):
    parent = _create_category(client, "测试删除大类")
    leaf = _create_category(client, "测试删除叶子", parent_id=parent["id"])

    resp = client.delete(f"/api/categories/{leaf['id']}", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    body = client.get("/api/categories", headers=ADMIN).json()
    assert all(i["id"] != leaf["id"] for i in body["items"])
    assert client.delete(f"/api/categories/{leaf['id']}", headers=ADMIN).status_code == 404

    # 无子类后可删大类
    assert client.delete(f"/api/categories/{parent['id']}", headers=ADMIN).status_code == 200


def test_delete_blocked_by_child(client, db_connection):
    parent = _create_category(client, "测试子阻大类")
    _create_category(client, "测试子阻叶子", parent_id=parent["id"])
    resp = client.delete(f"/api/categories/{parent['id']}", headers=ADMIN)
    assert resp.status_code == 422
    assert "子品类" in resp.json()["detail"]


def test_delete_blocked_by_price_item(client, db_connection):
    category = _make_leaf_with_price(db_connection, "测试价目阻")
    resp = client.delete(f"/api/categories/{category.id}", headers=ADMIN)
    assert resp.status_code == 422
    assert "价目" in resp.json()["detail"]


def test_delete_blocked_by_order_item(client, db_connection):
    category = _make_leaf_with_price(db_connection, "测试订单阻")
    order = Order(type="walkin", status="done", order_no="RTEST-1")
    db_connection.add(order)
    db_connection.flush()
    db_connection.add(OrderItem(
        order_id=order.id, category_id=category.id, pricing_type="weight",
        weight=Decimal("1.00"), unit_price=Decimal("1.00"), amount=Decimal("1.00"),
    ))
    db_connection.flush()

    resp = client.delete(f"/api/categories/{category.id}", headers=ADMIN)
    assert resp.status_code == 422
    assert "订单" in resp.json()["detail"]


def test_delete_blocked_by_inventory_flow(client, db_connection):
    category = _make_leaf_with_price(db_connection, "测试库存阻")
    db_connection.add(InventoryFlow(
        category_id=category.id, direction="in", weight=Decimal("1.00"), note="测试",
    ))
    db_connection.flush()

    resp = client.delete(f"/api/categories/{category.id}", headers=ADMIN)
    assert resp.status_code == 422
    assert "库存" in resp.json()["detail"]


def test_has_refs_reflects_references(client, db_connection):
    plain = _create_category(client, "测试引用态大类")
    plain_leaf = _create_category(client, "测试无引用叶子", parent_id=plain["id"])
    priced = _make_leaf_with_price(db_connection, "测试有引用叶子")

    body = client.get("/api/categories", headers=ADMIN).json()
    assert _item(client, body["items"], plain_leaf["id"])["has_refs"] is False
    assert _item(client, body["items"], priced.id)["has_refs"] is True
    # 有子品类即 has_refs（删除被阻塞，前端置灰删除键）
    assert _item(client, body["items"], plain["id"])["has_refs"] is True
