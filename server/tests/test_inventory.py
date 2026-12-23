from datetime import date, datetime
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
USER = {"Authorization": "Bearer mock-test-openid-inv"}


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
    parent = Category(name=f"测试库存大类-{name}", pricing_type=pricing_type)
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


def test_walkin_settlement_writes_in_flows(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "库存纸板", "0.80")
    ac = _make_priced_category(db_connection, "库存空调", "150", pricing_type="unit")

    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [
            {"category_id": paper.id, "weight": "5.55"},
            {"category_id": ac.id, "quantity": 1},
        ],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    order_no = resp.json()["order_no"]

    flows = db_connection.scalars(select(InventoryFlow)).all()
    assert len(flows) == 2
    assert all(f.direction == "in" for f in flows)
    by_cat = {f.category_id: f for f in flows}
    paper_flow = by_cat[paper.id]
    assert paper_flow.weight == Decimal("5.55")
    assert paper_flow.quantity is None
    assert paper_flow.settlement_id is not None
    assert paper_flow.note == f"{order_no} 结算入库"
    ac_flow = by_cat[ac.id]
    assert ac_flow.weight is None
    assert ac_flow.quantity == 1
    assert {f.settlement_id for f in flows} == {paper_flow.settlement_id}


def test_pickup_settlement_writes_in_flows(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "库存纸板", "0.80")
    order = _accepted_order(client, db_connection, paper.id, weight="10")

    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"],
        "items": [{"category_id": paper.id, "weight": "9.5"}],
        "method": "wechat_transfer",
    })
    assert resp.status_code == 200, resp.text

    flows = db_connection.scalars(select(InventoryFlow)).all()
    assert len(flows) == 1
    assert flows[0].direction == "in"
    assert flows[0].weight == Decimal("9.5")
    assert flows[0].note == f"{order['order_no']} 结算入库"


def test_failed_settlement_leaves_no_flows(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "库存纸板", "0.80")
    priced_id = paper.id
    unpriced_parent = Category(name="测试库存大类-未定价", pricing_type="weight")
    db_connection.add(unpriced_parent)
    db_connection.flush()
    unpriced = Category(name="库存未定价", parent_id=unpriced_parent.id, pricing_type="weight")
    db_connection.add(unpriced)
    db_connection.flush()

    def flow_count() -> int:
        return db_connection.scalar(select(func.count(InventoryFlow.id)))

    # pending / done / cancelled 三种 409
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup",
        "address": "翠湖苑 3 栋 502",
        "time_slot": "明天上午 9:00–12:00",
        "contact_phone": "13800009999",
        "items": [{"category_id": priced_id, "weight": "1"}],
    })
    assert resp.status_code == 200, resp.text
    pending_order = resp.json()
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": pending_order["id"],
        "items": [{"category_id": priced_id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 409
    assert flow_count() == 0

    done_order = _accepted_order(client, db_connection, priced_id, weight="1")
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": done_order["id"],
        "items": [{"category_id": priced_id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    assert flow_count() == 1  # 成功结算本身写一条
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": done_order["id"],
        "items": [{"category_id": priced_id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 409
    assert flow_count() == 1  # 重复结算不再新增

    cancelled = _accepted_order(client, db_connection, priced_id, weight="1")
    resp = client.post(f"/api/admin/orders/{cancelled['id']}/cancel", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": cancelled["id"],
        "items": [{"category_id": priced_id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 409
    assert flow_count() == 1

    # 422：未定价品类且未手填单价
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": unpriced.id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 422
    assert flow_count() == 1


def test_flow_links_settlement(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "库存纸板", "0.80")
    order = _accepted_order(client, db_connection, paper.id, weight="10")

    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"],
        "items": [{"category_id": paper.id, "weight": "2"}],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text

    flow = db_connection.scalar(select(InventoryFlow))
    settlement = db_connection.get(Settlement, flow.settlement_id)
    assert settlement is not None
    assert settlement.order_id == order["id"]
    assert settlement.amount == Decimal("1.60")


def _make_two_leaves_same_parent(db: Session, parent_name: str, leaves: list[tuple[str, str]]) -> list[Category]:
    """同一大类下造多个已定价叶子品类，返回叶子列表。"""
    parent = Category(name=parent_name, pricing_type="weight")
    db.add(parent)
    db.flush()
    day = date.today().isoformat()
    price_list = db.scalar(select(PriceList).where(PriceList.effective_date == day))
    if price_list is None:
        price_list = PriceList(effective_date=day)
        db.add(price_list)
        db.flush()
    result = []
    for name, price in leaves:
        category = Category(name=name, parent_id=parent.id, pricing_type="weight")
        db.add(category)
        db.flush()
        db.add(PriceItem(
            price_list_id=price_list.id,
            category_id=category.id,
            unit_price=Decimal(price),
            unit="kg",
        ))
        result.append(category)
    db.flush()
    return result


def test_inventory_aggregates_by_category(client, db_connection):
    _clear(db_connection)
    paper, news = _make_two_leaves_same_parent(
        db_connection, "测试库存大类-废纸", [("聚合纸板", "0.80"), ("聚合报纸", "1.20")]
    )
    ac = _make_priced_category(db_connection, "聚合空调", "150", pricing_type="unit")

    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [
            {"category_id": paper.id, "weight": "5"},
            {"category_id": news.id, "weight": "2"},
            {"category_id": ac.id, "quantity": 1},
        ],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    order_no = resp.json()["order_no"]

    # 同品类第二次结算：累计必须累加（防 SUM 被误改成 MAX 后测试仍绿）
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text

    resp = client.get("/api/inventory", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    paper_row = next(i for i in body["items"] if i["category_id"] == paper.id)
    assert paper_row["name"] == "聚合纸板"
    assert paper_row["parent_name"] == "测试库存大类-废纸"
    assert paper_row["pricing_type"] == "weight"
    assert paper_row["total_weight"] == "6.00"
    assert paper_row["total_quantity"] == 0
    news_row = next(i for i in body["items"] if i["category_id"] == news.id)
    assert news_row["total_weight"] == "2.00"
    ac_row = next(i for i in body["items"] if i["category_id"] == ac.id)
    assert ac_row["total_quantity"] == 1
    assert ac_row["total_weight"] == "0.00"
    assert ac_row["last_in_at"]

    assert body["total_categories"] == 3
    assert body["total_weight"] == "8.00"
    assert body["total_quantity"] == 1

    hits = [r for r in body["recent"] if order_no in (r["note"] or "")]
    assert len(hits) == 3
    assert all(r["direction"] == "in" for r in hits)
    by_name = {r["category_name"]: r for r in hits}
    assert by_name["聚合纸板"]["weight"] == "5.00"
    assert by_name["聚合空调"]["weight"] is None
    assert by_name["聚合空调"]["quantity"] == 1


def test_inventory_excludes_failed_and_empty(client, db_connection):
    _clear(db_connection)
    unpriced_parent = Category(name="测试库存大类-未定价", pricing_type="weight")
    db_connection.add(unpriced_parent)
    db_connection.flush()
    unpriced = Category(name="库存未定价", parent_id=unpriced_parent.id, pricing_type="weight")
    db_connection.add(unpriced)
    db_connection.flush()

    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": unpriced.id, "weight": "1"}],
        "method": "cash",
    })
    assert resp.status_code == 422

    resp = client.get("/api/inventory", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["items"] == []
    assert body["recent"] == []
    assert body["total_categories"] == 0
    assert body["total_weight"] == "0.00"
    assert body["total_quantity"] == 0


def test_inventory_requires_admin(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/inventory").status_code == 401


def test_inventory_outbound_only_category_excluded_from_items_but_shown_in_recent(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "库存纸板", "0.80")
    # 纯出库属数据异常（API 已不可能造出）：items 仍排除（否则 last_in_at 为 NULL 会 500），
    # recent 双向展示（0.11.0 起出库也是合法流水）
    db_connection.add(InventoryFlow(
        category_id=paper.id, direction="out", weight=Decimal("1.00"), note="测试出库",
    ))
    db_connection.flush()

    resp = client.get("/api/inventory", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["items"] == []
    assert len(body["recent"]) == 1
    assert body["recent"][0]["direction"] == "out"


def test_inventory_nets_outbound(client, db_connection):
    """净结余语义：in 3.00 − out 1.00 = 2.00；recent 双向按时间倒序。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "净额纸板", "0.80")
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "3"}], "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    assert client.post("/api/sales", headers=ADMIN, json={
        "amount": "10.00", "memo": "净额出库", "method": "cash",
        "category_id": paper.id, "weight": "1",
    }).status_code == 200

    body = client.get("/api/inventory", headers=ADMIN).json()
    row = next(i for i in body["items"] if i["category_id"] == paper.id)
    assert row["total_weight"] == "2.00"
    assert body["total_weight"] == "2.00"
    directions = [f["direction"] for f in body["recent"]]
    assert directions.count("out") == 1
    assert directions.count("in") == 1


def test_inventory_nets_unit_category_and_keeps_inbound_timestamp(client, db_connection):
    """按件品类：weight 全 NULL 时净件数聚合、kg 为 0.00，last_in_at 仍是最初入库时刻。"""
    _clear(db_connection)
    ac = _make_priced_category(db_connection, "净额空调", "150.00", pricing_type="unit")
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": ac.id, "quantity": 3}], "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    inbound_at = db_connection.scalar(
        select(InventoryFlow.created_at).where(InventoryFlow.category_id == ac.id)
    )
    assert client.post("/api/sales", headers=ADMIN, json={
        "amount": "300.00", "memo": "卖出一台", "method": "cash",
        "category_id": ac.id, "quantity": 1,
    }).status_code == 200

    body = client.get("/api/inventory", headers=ADMIN).json()
    row = next(i for i in body["items"] if i["category_id"] == ac.id)
    assert row["total_quantity"] == 2
    assert row["total_weight"] == "0.00"  # SUM 跳过 NULL，coalesce 归零
    assert datetime.fromisoformat(row["last_in_at"]) == inbound_at  # 出库不改写入库时间


# ---------- 0.18.0：出入库流水品类/方向筛选 + 分页 ----------


def test_inventory_flow_filter_and_pagination(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "分页纸板", "0.80")
    iron = _make_priced_category(db_connection, "分页废铁", "1.50")
    base = datetime(2026, 12, 10, 8, 0)
    for i in range(25):
        db_connection.add(InventoryFlow(
            category_id=paper.id, direction="in" if i % 2 == 0 else "out",
            weight=Decimal("2.00"), note=f"纸板流水{i:02d}", created_at=base.replace(minute=i),
        ))
    db_connection.add(InventoryFlow(
        category_id=iron.id, direction="in", weight=Decimal("5.00"), note="废铁入库", created_at=base,
    ))
    # 第二品类也有出库流水：确保移除 category_id 谓词会改变 total 与行集合（0.18.0 审查修复）
    db_connection.add(InventoryFlow(
        category_id=iron.id, direction="out", weight=Decimal("0.50"), note="废铁出库", created_at=base,
    ))
    db_connection.flush()

    all_page1 = client.get("/api/inventory", headers=ADMIN).json()
    assert all_page1["recent_total"] == 27 and len(all_page1["recent"]) == 20
    assert all_page1["recent_page"] == 1 and all_page1["recent_page_size"] == 20

    out_page = client.get(
        f"/api/inventory?category_id={paper.id}&direction=out&page=1&page_size=10", headers=ADMIN,
    ).json()
    assert out_page["recent_total"] == 12 and len(out_page["recent"]) == 10
    assert all(f["category_name"] == "分页纸板" and f["direction"] == "out" for f in out_page["recent"])
    # 库存结余汇总不受流水筛选影响
    assert out_page["total_categories"] == 2 and out_page["total_weight"] == "6.50"

    out_p2 = client.get(
        f"/api/inventory?category_id={paper.id}&direction=out&page=2&page_size=10", headers=ADMIN,
    ).json()
    assert out_p2["recent_total"] == 12 and len(out_p2["recent"]) == 2
    ids_1 = {f["id"] for f in out_page["recent"]}
    assert ids_1.isdisjoint({f["id"] for f in out_p2["recent"]})

    assert client.get("/api/inventory?direction=bogus", headers=ADMIN).status_code == 422
