from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.entities import Sale

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _clear(db: Session) -> None:
    db.execute(delete(Sale))
    db.flush()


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
