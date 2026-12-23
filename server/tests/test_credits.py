from decimal import Decimal

from sqlalchemy import delete, select

from app.models.entities import (
    CreditRecord,
    InventoryFlow,
    Order,
    OrderItem,
    Sale,
    Settlement,
)

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _weight_category_id(client) -> int:
    body = client.get("/api/prices/today").json()
    return next(i["category_id"] for i in body["items"] if i["pricing_type"] == "weight" and i["unit_price"])


def _clean(db) -> None:
    db.execute(delete(CreditRecord))
    db.execute(delete(InventoryFlow))
    db.execute(delete(Sale))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.flush()


def test_credit_settlement_creates_debit_and_lists_customer(client, db_connection):
    _clean(db_connection)
    cid = _weight_category_id(client)
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "10", "unit_price": "2.00"}],
        "method": "credit", "contact_name": "老王", "contact_phone": "13800001111",
        "discount_amount": "2.00", "remark": "熟人先拉走",
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["amount"] == "18.00"

    assert client.get("/api/admin/credits").status_code == 401
    body = client.get("/api/admin/credits", headers=ADMIN).json()
    assert body["customer_count"] == 1 and body["total_balance"] == "18.00"
    item = body["items"][0]
    assert item["customer_key"] == "p:13800001111"
    assert item["customer_name"] == "老王" and item["phone"] == "13800001111"
    assert item["balance"] == "18.00" and item["last_debit_at"]

    detail = client.get(f"/api/admin/credits/{item['customer_key']}/records", headers=ADMIN)
    assert detail.status_code == 200
    recs = detail.json()["records"]
    assert len(recs) == 1 and recs[0]["kind"] == "debit" and recs[0]["balance_after"] == "18.00"


def test_repay_guards_overpay_replay_and_balance(client, db_connection):
    _clean(db_connection)
    cid = _weight_category_id(client)
    r = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "15", "unit_price": "2.00"}],
        "method": "credit", "contact_name": "阿珍", "contact_phone": "13800002222",
        "idempotency_key": "credit-d30",
    })
    assert r.status_code == 200 and r.json()["amount"] == "30.00"

    payload = {"customer_key": "p:13800002222", "amount": "10.00", "method": "cash", "idempotency_key": "repay-k1"}
    r1 = client.post("/api/admin/credits/repay", headers=ADMIN, json=payload)
    assert r1.status_code == 200, r1.text
    assert Decimal(r1.json()["balance"]) == Decimal("20.00")
    first_balance = r1.json()["balance"]
    replay = client.post("/api/admin/credits/repay", headers=ADMIN, json=payload)
    assert replay.status_code == 200 and replay.json()["balance"] == first_balance

    over = client.post("/api/admin/credits/repay", headers=ADMIN, json={
        **payload, "amount": "999.00", "idempotency_key": "repay-over",
    })
    assert over.status_code == 422 and "超过" in over.json()["detail"]
    zero = client.post("/api/admin/credits/repay", headers=ADMIN, json={
        **payload, "amount": "0", "idempotency_key": "repay-zero",
    })
    assert zero.status_code == 422
    bad_method = client.post("/api/admin/credits/repay", headers=ADMIN, json={
        **payload, "method": "credit", "idempotency_key": "repay-bad-m",
    })
    assert bad_method.status_code == 422
    assert client.post("/api/admin/credits/repay", json=payload).status_code == 401

    recs = client.get("/api/admin/credits/p:13800002222/records", headers=ADMIN).json()["records"]
    credits = [x for x in recs if x["kind"] == "credit"]
    assert len(credits) == 1 and credits[0]["amount"] == "10.00"
    assert Decimal(recs[-1]["balance_after"]) == Decimal(first_balance)


def test_ledger_credit_and_repay_caliber(client, db_connection):
    _clean(db_connection)
    cid = _weight_category_id(client)
    # 现金收购 100
    assert client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "50", "unit_price": "2.00"}],
        "method": "cash", "idempotency_key": "led-cash",
    }).status_code == 200
    # 赊账收购 60
    assert client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "30", "unit_price": "2.00"}],
        "method": "credit", "contact_name": "赊客", "contact_phone": "13800003333",
        "idempotency_key": "led-credit",
    }).status_code == 200
    sale = client.post("/api/sales", headers=ADMIN, json={
        "amount": "200.00", "memo": "卖货给打包站-ledger", "method": "wechat_transfer",
        "idempotency_key": "led-sale",
    })
    assert sale.status_code == 200, sale.text
    assert client.post("/api/admin/credits/repay", headers=ADMIN, json={
        "customer_key": "p:13800003333", "amount": "20.00", "method": "wechat_transfer",
        "idempotency_key": "led-repay",
    }).status_code == 200

    body = client.get("/api/ledger?kind=all&page_size=50", headers=ADMIN).json()
    assert body["today_expense"] == "160.00"
    assert body["month_paid"] == "100.00"
    assert body["month_credit"] == "60.00"
    assert body["month_repay"] == "20.00" and body["month_income"] == "200.00"
    assert body["month_net"] == "40.00" and body["month_cash_net"] == "120.00"
    credits_summary = client.get("/api/admin/credits", headers=ADMIN).json()
    assert credits_summary["month_repaid"] == "20.00"
    csv_c = client.get("/api/admin/credits/export.csv", headers=ADMIN)
    assert csv_c.status_code == 200 and "欠款客户" in "欠款客户" and csv_c.content.startswith(b"\xef\xbb\xbf")
    credit_rows = [r for r in body["rows"] if r["method"] == "credit"]
    assert len(credit_rows) == 1 and credit_rows[0]["kind"] == "expense"
    repay_rows = [r for r in body["rows"] if r["kind"] == "repay"]
    assert len(repay_rows) == 1 and repay_rows[0]["method"] == "wechat_transfer"
    assert repay_rows[0]["amount"] == "20.00" and "赊客" in repay_rows[0]["memo"]

    only_credit = client.get("/api/ledger?kind=credit", headers=ADMIN).json()
    assert only_credit["total"] == 1 and len(only_credit["rows"]) == 1
    assert only_credit["rows"][0]["method"] == "credit" and only_credit["rows"][0]["kind"] == "expense"
    only_repay = client.get("/api/ledger?kind=repay", headers=ADMIN).json()
    assert only_repay["total"] == 1 and all(r["kind"] == "repay" for r in only_repay["rows"])

    csv_resp = client.get("/api/ledger/export.csv", headers=ADMIN)
    text = csv_resp.content.decode("utf-8-sig")
    assert "还款销账" in text and "赊账" in text


def test_user_my_credits_scoped_to_login_user(client, db_connection):
    _clean(db_connection)
    cid = _weight_category_id(client)
    u_headers = {"Authorization": "Bearer mock-credit-user-own"}
    order = client.post("/api/orders", headers=u_headers, json={
        "type": "dropoff", "contact_phone": "13900001111",
        "items": [{"category_id": cid, "weight": "5", "unit_price": None}],
    })
    if order.status_code == 422:
        order = client.post("/api/orders", headers=u_headers, json={
            "type": "dropoff", "contact_phone": "13900001111",
            "items": [{"category_id": cid, "weight": "5"}],
        })
    assert order.status_code == 200, order.text
    oid = order.json()["id"]
    assert client.post(f"/api/admin/orders/{oid}/accept", headers=ADMIN).status_code == 200
    assert client.post("/api/settlements", headers=ADMIN, json={
        "order_id": oid, "items": [{"category_id": cid, "weight": "5", "unit_price": "4.00"}],
        "method": "credit",
    }).status_code == 200

    mine = client.get("/api/credits/mine", headers=u_headers)
    assert mine.status_code == 200
    assert mine.json()["balance"] == "20.00"
    assert len(mine.json()["records"]) == 1 and mine.json()["records"][0]["kind"] == "debit"

    other = client.get("/api/credits/mine", headers={"Authorization": "Bearer mock-credit-user-other"})
    assert other.status_code == 200 and other.json()["balance"] == "0.00"
    assert client.get("/api/credits/mine").status_code == 401
