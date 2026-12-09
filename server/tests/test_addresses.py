from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Address,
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
H = {"Authorization": "Bearer mock-test-openid-addr"}


def _clear(db: Session) -> None:
    db.execute(delete(Address))
    db.execute(delete(InventoryFlow))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.execute(delete(User).where(User.openid.like("test-openid-%")))
    db.execute(delete(PriceChangeLog))
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def test_address_crud_roundtrip(client, db_connection):
    _clear(db_connection)
    resp = client.post("/api/addresses", headers=H, json={
        "tag": "家", "text": "青山区 建设一路 128 号 3 栋 502", "contact": "陈女士 · 13800003721",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["tag"] == "家"
    aid = body["id"]

    items = client.get("/api/addresses", headers=H).json()["items"]
    assert [a["id"] for a in items] == [aid]
    assert items[0]["text"].startswith("青山区")

    assert client.delete(f"/api/addresses/{aid}", headers=H).json() == {"ok": True}
    assert client.get("/api/addresses", headers=H).json()["items"] == []


def test_address_validation_and_limit(client, db_connection):
    _clear(db_connection)
    for bad in ({"tag": " ", "text": "x", "contact": "y"},
                {"tag": "家", "text": "", "contact": "y"},
                {"tag": "家", "text": "x", "contact": "  "},
                {"tag": "超长" * 5, "text": "x", "contact": "y"},
                {"tag": "家", "text": "长" * 121, "contact": "y"}):
        resp = client.post("/api/addresses", headers=H, json=bad)
        assert resp.status_code == 422, f"{bad} 必须 422: {resp.text}"
    for i in range(10):
        assert client.post("/api/addresses", headers=H,
                           json={"tag": f"址{i}", "text": "某址", "contact": "某人"}).status_code == 200
    resp = client.post("/api/addresses", headers=H, json={"tag": "第十一", "text": "x", "contact": "y"})
    assert resp.status_code == 422
    assert "10" in resp.json()["detail"]


def test_address_ownership_and_auth(client, db_connection):
    _clear(db_connection)
    aid = client.post("/api/addresses", headers=H,
                      json={"tag": "家", "text": "某址", "contact": "某人"}).json()["id"]
    other = {"Authorization": "Bearer mock-test-openid-other"}
    assert client.get("/api/addresses", headers=other).json()["items"] == []
    assert client.delete(f"/api/addresses/{aid}", headers=other).status_code == 404, "他人地址 404 不泄露存在性"
    assert client.get("/api/addresses").status_code == 401
    assert client.delete(f"/api/addresses/{aid}").status_code == 401


def test_order_out_has_settled_at(client, db_connection):
    _clear(db_connection)
    parent = Category(name="测试地址大类", pricing_type="weight")
    db_connection.add(parent)
    db_connection.flush()
    paper = Category(name="地址纸板", parent_id=parent.id, pricing_type="weight")
    db_connection.add(paper)
    db_connection.flush()
    from datetime import date
    from decimal import Decimal
    price_list = PriceList(effective_date=date.today().isoformat())
    db_connection.add(price_list)
    db_connection.flush()
    db_connection.add(PriceItem(price_list_id=price_list.id, category_id=paper.id,
                                unit_price=Decimal("0.80"), unit="kg"))
    db_connection.flush()

    order = client.post("/api/orders", headers=H, json={
        "type": "dropoff", "items": [{"category_id": paper.id, "weight": "5"}],
    }).json()
    detail = client.get(f"/api/orders/{order['id']}", headers=H).json()
    assert detail["settled_at"] is None

    client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"], "items": [{"category_id": paper.id, "weight": "4.5"}], "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    detail = client.get(f"/api/orders/{order['id']}", headers=H).json()
    assert detail["settled_at"] is not None
    assert "T" in detail["settled_at"], "iso 格式"


def test_address_rejects_nul_char(client, db_connection):
    """NUL 字符会在 psycopg 写库时抛 DataError → 500，应在校验阶段 422。"""
    _clear(db_connection)
    resp = client.post("/api/addresses", headers=H, json={
        "tag": "家", "text": "建设一路\x00128号", "contact": "陈女士 13800003721",
    })
    assert resp.status_code == 422
