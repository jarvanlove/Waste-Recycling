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
    # 叶子名全站唯一：另一大类下同名也 422（0.12.0 起下单页按 id 选品，此为展示一致性数据卫生约束，见 categories._check_name_taken）
    parent2 = _create_category(client, "测试校验大类贰")
    resp = client.post("/api/categories", headers=ADMIN, json={
        "name": "测试校验叶子", "parent_id": parent2["id"],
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


def test_update_pricing_type_keeps_historical_list_untouched(client, db_connection):
    """无当日价目时 _latest_price_list 回退历史列表：历史计量是快照，改型不得改写。"""
    from datetime import timedelta

    category = _make_leaf_with_price(db_connection, "测试历史不改")
    today = date.today()
    price_list = db_connection.scalar(select(PriceList).where(PriceList.effective_date == today.isoformat()))
    # 挪到「最近一份其他历史列表」之前，保证回退选中的是别人而非挪过去的自己——
    # 原逻辑挪到第一个空闲昨天，在今天与最近价目隔天（如 12-11 vs 12-09）时会撞上自己（0.17.0 日期漂移修复）
    others = db_connection.scalars(
        select(PriceList).where(PriceList.id != price_list.id).order_by(PriceList.effective_date.desc())
    ).all()
    if others:
        taken = {p.effective_date for p in others}
        past = date.fromisoformat(others[0].effective_date) - timedelta(days=1)
        while past.isoformat() in taken:
            past -= timedelta(days=1)
    else:
        # 对照列表放昨天，fixture 挪到前天，保证回退选中的是对照列表而非 fixture 自己
        past = today - timedelta(days=2)
        db_connection.add(PriceList(effective_date=(past + timedelta(days=1)).isoformat()))
        db_connection.flush()
    # 把价目挪到过去（模拟「今日无价目」）
    price_list.effective_date = past.isoformat()
    db_connection.flush()
    # 0.12.0 审查修复：fixture 品类必须挂在 router 实际回退选中的那份历史列表上
    # （挪走今日列表后，最近历史是昨日残留列表而非挪过去的这份）——否则 guard 被移除时
    # 同步命中 0 行，回归假绿
    fallback = db_connection.scalar(
        select(PriceList).where(PriceList.effective_date < today.isoformat())
        .order_by(PriceList.effective_date.desc())
    )
    assert fallback is not None and fallback.id != price_list.id
    db_connection.add(PriceItem(
        price_list_id=fallback.id, category_id=category.id,
        unit_price=Decimal("1.00"), unit="kg",
    ))
    db_connection.flush()

    assert client.put(f"/api/categories/{category.id}", headers=ADMIN, json={
        "pricing_type": "unit",
    }).status_code == 200
    item = db_connection.scalar(select(PriceItem).where(
        PriceItem.price_list_id == fallback.id,
        PriceItem.category_id == category.id,
    ))
    assert item.unit == "kg", "历史价目 unit 不得被改型同步改写（fixture 挂在 router 实际回退列表上）"


def test_update_pricing_type_blocked_by_open_order(client, db_connection):
    """已下单/已接单按旧计价方式快照开单（称重台按重预填），改型会让结算 422——必须先清订单。"""
    category = _make_leaf_with_price(db_connection, "测试订单阻改型")
    order = Order(type="home", status="accepted", order_no="RTEST-PT-1")
    db_connection.add(order)
    db_connection.flush()
    db_connection.add(OrderItem(
        order_id=order.id, category_id=category.id, pricing_type="weight",
        weight=Decimal("5.00"), unit_price=Decimal("1.00"), amount=Decimal("5.00"),
    ))
    db_connection.flush()

    resp = client.put(f"/api/categories/{category.id}", headers=ADMIN, json={"pricing_type": "unit"})
    assert resp.status_code == 422
    assert "未完成的订单" in resp.json()["detail"]

    # 取消订单后可改型
    order.status = "cancelled"
    db_connection.flush()
    assert client.put(f"/api/categories/{category.id}", headers=ADMIN, json={
        "pricing_type": "unit",
    }).status_code == 200


def test_whitespace_only_name_rejected(client, db_connection):
    parent = _create_category(client, "测试空白大类")
    assert client.post("/api/categories", headers=ADMIN, json={"name": "   "}).status_code == 422
    assert client.post("/api/categories", headers=ADMIN, json={
        "name": " \t ", "parent_id": parent["id"],
    }).status_code == 422
    leaf = _create_category(client, "测试空白叶子", parent_id=parent["id"])
    assert client.put(f"/api/categories/{leaf['id']}", headers=ADMIN, json={"name": " "}).status_code == 422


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


def test_system_category_flag_and_delete_guard(client, db_connection):
    from app.models.entities import Category
    from app.constants import MIXED_STAGING_NAME
    if not db_connection.query(Category).filter_by(name=MIXED_STAGING_NAME).first():
        parent = Category(name="测试混装大类", parent_id=None, pricing_type="weight", sort=99, unit="kg")
        db_connection.add(parent)
        db_connection.flush()
        db_connection.add(Category(name=MIXED_STAGING_NAME, parent_id=parent.id, pricing_type="weight", sort=99, unit="kg"))
        db_connection.flush()
    body = client.get("/api/categories", headers=ADMIN).json()
    sys_rows = [c for c in body["items"] if c.get("is_system")]
    normal = [c for c in body["items"] if c["name"] != "混装暂存"]
    assert all(c.get("is_system") is False for c in normal)
    assert len(sys_rows) == 1 and sys_rows[0]["name"] == "混装暂存"
    resp = client.delete(f"/api/categories/{sys_rows[0]['id']}", headers=ADMIN)
    assert resp.status_code == 422
