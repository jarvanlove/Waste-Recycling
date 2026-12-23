from decimal import Decimal

from sqlalchemy import delete, func, select

from app.constants import MIXED_STAGING_NAME
from app.models.entities import (
    Category,
    CreditRecord,
    InventoryFlow,
    Order,
    OrderItem,
    Settlement,
)

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _staging_id(db) -> int:
    cid = db.scalar(select(Category.id).where(
        Category.name == MIXED_STAGING_NAME, Category.parent_id.isnot(None),
    ))
    assert cid is not None, "迁移/种子必须已建「混装暂存」叶子品类"
    return cid


def _two_real_leaves(client, db) -> tuple[int, int, int]:
    staging = _staging_id(db)
    parents = db.scalars(select(Category).where(Category.parent_id.is_(None))).all()
    parent_id = parents[0].id
    leaves = db.scalars(
        select(Category.id).where(
            Category.parent_id.isnot(None),
            Category.id != staging,
            Category.pricing_type == "weight",
        ).limit(2)
    ).all()
    assert len(leaves) == 2
    return leaves[0], leaves[1], parent_id


def _clean(db) -> None:
    db.execute(delete(CreditRecord))
    db.execute(delete(InventoryFlow).where(InventoryFlow.mixed_batch_id.isnot(None)))
    db.execute(delete(InventoryFlow))
    from app.models.entities import MixedBatch, MixedBatchItem, MixedBatchSort
    db.execute(delete(MixedBatchSort))
    db.execute(delete(MixedBatchItem))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.execute(delete(MixedBatch))
    db.flush()


def _net_total_weight(db) -> Decimal:
    in_w = db.scalar(select(func.coalesce(func.sum(InventoryFlow.weight), 0)).where(InventoryFlow.direction == "in")) or Decimal("0")
    out_w = db.scalar(select(func.coalesce(func.sum(InventoryFlow.weight), 0)).where(InventoryFlow.direction == "out")) or Decimal("0")
    return in_w - out_w


def test_mixed_create_exact_amount_idempotent_and_credit(client, db_connection):
    _clean(db_connection)
    assert client.get("/api/admin/mixed-batches").status_code == 401
    payload = {
        "total_weight": "33.33", "gross_amount": "100.00", "discount_amount": "5.00",
        "method": "cash", "contact_name": "散客李", "contact_phone": "13700001111",
        "idempotency_key": "mb-create-1",
    }
    r = client.post("/api/admin/mixed-batches", headers=ADMIN, json=payload)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["batch_no"].startswith("MB") and b["amount"] == "95.00" and b["gross_amount"] == "100.00"
    assert b["total_weight"] == "33.33" and b["remaining_weight"] == "33.33" and b["status"] == "open"

    replay = client.post("/api/admin/mixed-batches", headers=ADMIN, json=payload)
    assert replay.status_code == 200 and replay.json()["id"] == b["id"]
    assert db_connection.scalar(select(func.count(Settlement.id))) == 1

    staging = _staging_id(db_connection)
    item = db_connection.scalar(select(OrderItem).where(OrderItem.order_id == b["order_id"]))
    assert item.category_id == staging and Decimal(item.weight) == Decimal("33.33")
    assert Decimal(item.amount) == Decimal("100.00")  # 原价一口价；实付 95 在 Settlement
    flows = db_connection.scalars(select(InventoryFlow).where(InventoryFlow.mixed_batch_id == b["id"])).all()
    assert len(flows) == 1 and flows[0].direction == "in" and Decimal(flows[0].weight) == Decimal("33.33")

    # 混装赊账：无电话拒绝，有电话写 debit
    assert client.post("/api/admin/mixed-batches", headers=ADMIN, json={
        "total_weight": "10", "gross_amount": "50", "method": "credit",
    }).status_code == 422
    cr = client.post("/api/admin/mixed-batches", headers=ADMIN, json={
        "total_weight": "10", "gross_amount": "50", "method": "credit",
        "contact_phone": "13700002222", "contact_name": "赊混客", "idempotency_key": "mb-credit-1",
    })
    assert cr.status_code == 200, cr.text
    debits = db_connection.scalars(select(CreditRecord).where(CreditRecord.kind == "debit")).all()
    assert len(debits) == 1 and Decimal(debits[0].amount) == Decimal("50.00")


def test_mixed_sort_conservation_overdraw_idempotency_and_tail_loss(client, db_connection):
    _clean(db_connection)
    cat_a, cat_b, parent_id = _two_real_leaves(client, db_connection)
    staging = _staging_id(db_connection)
    b = client.post("/api/admin/mixed-batches", headers=ADMIN, json={
        "total_weight": "100.00", "gross_amount": "200.00", "method": "cash", "idempotency_key": "mb-sort-base",
    }).json()

    before_total = _net_total_weight(db_connection)
    s1_payload = {
        "items": [{"category_id": cat_a, "weight": "40.00"}, {"category_id": cat_b, "weight": "30.00"}],
        "idempotency_key": "mb-sort-1",
    }
    r1 = client.post(f"/api/admin/mixed-batches/{b['id']}/sort", headers=ADMIN, json=s1_payload)
    assert r1.status_code == 200, r1.text
    assert r1.json()["remaining_weight"] == "30.00" and r1.json()["status"] == "open"
    assert _net_total_weight(db_connection) == before_total, "拆包不得改变库存总净重"
    # 混装暂存剩 30，A +40，B +30
    def cat_net(cid):
        in_w = db_connection.scalar(select(func.coalesce(func.sum(InventoryFlow.weight), 0)).where(
            InventoryFlow.category_id == cid, InventoryFlow.direction == "in")) or Decimal("0")
        out_w = db_connection.scalar(select(func.coalesce(func.sum(InventoryFlow.weight), 0)).where(
            InventoryFlow.category_id == cid, InventoryFlow.direction == "out")) or Decimal("0")
        return in_w - out_w
    assert cat_net(staging) == Decimal("30.00") and cat_net(cat_a) == Decimal("40.00") and cat_net(cat_b) == Decimal("30.00")

    # 幂等重放不再扣减
    again = client.post(f"/api/admin/mixed-batches/{b['id']}/sort", headers=ADMIN, json=s1_payload)
    assert again.status_code == 200 and again.json()["remaining_weight"] == "30.00"
    assert _net_total_weight(db_connection) == before_total

    # 超拆 422
    over = client.post(f"/api/admin/mixed-batches/{b['id']}/sort", headers=ADMIN, json={
        "items": [{"category_id": cat_a, "weight": "35.00"}], "idempotency_key": "mb-sort-over",
    })
    assert over.status_code == 422 and "剩余" in over.json()["detail"]

    # 非叶子与混装暂存品类拒绝
    for bad_cid in (parent_id, staging):
        bad = client.post(f"/api/admin/mixed-batches/{b['id']}/sort", headers=ADMIN, json={
            "items": [{"category_id": bad_cid, "weight": "1.00"}],
        })
        assert bad.status_code == 422, (bad_cid, bad.text)

    # 尾差 0.5kg 内标记完结损耗：出账含损耗，总净重只减真实损耗 0.40
    before_close_total = _net_total_weight(db_connection)
    fin = client.post(f"/api/admin/mixed-batches/{b['id']}/sort", headers=ADMIN, json={
        "items": [{"category_id": cat_a, "weight": "29.60"}],
        "close_remaining": True, "idempotency_key": "mb-sort-fin",
    })
    assert fin.status_code == 200, fin.text
    assert fin.json()["status"] == "closed" and fin.json()["remaining_weight"] == "0.00"
    assert _net_total_weight(db_connection) == before_close_total - Decimal("0.40")
    assert cat_net(staging) == Decimal("0.00"), "完结后混装暂存不得留幽灵库存"
    # 已完结不能再拆
    closed = client.post(f"/api/admin/mixed-batches/{b['id']}/sort", headers=ADMIN, json={
        "items": [{"category_id": cat_a, "weight": "1.00"}],
    })
    assert closed.status_code in (409, 422)

    # 超 0.5kg 尾差不允许多余损耗完结
    b2 = client.post("/api/admin/mixed-batches", headers=ADMIN, json={
        "total_weight": "10.00", "gross_amount": "20.00", "method": "cash",
    }).json()
    bad_close = client.post(f"/api/admin/mixed-batches/{b2['id']}/sort", headers=ADMIN, json={
        "items": [{"category_id": cat_a, "weight": "5.00"}], "close_remaining": True,
    })
    assert bad_close.status_code == 422

    listing = client.get("/api/admin/mixed-batches?status=open", headers=ADMIN).json()
    assert all(x["status"] == "open" for x in listing["items"])
    closed_list = client.get("/api/admin/mixed-batches?status=closed", headers=ADMIN).json()
    assert closed_list["total"] >= 1 and all(x["status"] == "closed" for x in closed_list["items"])
