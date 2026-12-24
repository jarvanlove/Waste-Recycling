"""0.27.0：结算红冲作废（库存/台账/欠款/预约单联动）、自助改密码、免估重看货单。"""
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.models.entities import (
    Category,
    CreditRecord,
    InventoryFlow,
    Order,
    OrderItem,
    PriceItem,
    PriceList,
    Settlement,
    SiteSettings,
    User,
)
from app.routers import admin_auth

ADMIN = {"X-Admin-Token": "test-admin-token"}
USER = {"Authorization": "Bearer mock-test-openid-027"}


def _clean_business(db) -> None:
    db.execute(delete(CreditRecord))
    db.execute(delete(InventoryFlow))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.flush()


def _future_slot() -> dict:
    now = datetime.now()
    for label, hour in (("09:00–12:00", 9), ("14:00–17:00", 14), ("18:00–20:00", 18)):
        if now.hour < hour:
            return {"slot_date": date.today().isoformat(), "time_slot": label}
    return {"slot_date": (date.today() + timedelta(days=1)).isoformat(), "time_slot": "09:00–12:00"}


def _priced_ids(client) -> tuple[int, int | None]:
    items = client.get("/api/prices/today").json()["items"]
    wid = next(i["category_id"] for i in items if i["pricing_type"] == "weight" and i["unit_price"])
    uid = next((i["category_id"] for i in items if i["pricing_type"] == "unit" and i["unit_price"]), None)
    return wid, uid


def _net_weight(db) -> Decimal:
    in_w = db.scalar(select(func.coalesce(func.sum(InventoryFlow.weight), 0)).where(InventoryFlow.direction == "in")) or Decimal("0")
    out_w = db.scalar(select(func.coalesce(func.sum(InventoryFlow.weight), 0)).where(InventoryFlow.direction == "out")) or Decimal("0")
    return Decimal(in_w) - Decimal(out_w)


def test_void_walkin_settlement_restores_stock_ledger_and_summary(client, db_connection):
    _clean_business(db_connection)
    cid, _ = _priced_ids(client)
    base_stock = _net_weight(db_connection)

    s = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "12.5", "unit_price": "2.00"}],
        "method": "cash", "idempotency_key": "void-walkin-1",
    })
    assert s.status_code == 200 and "id" in s.json()
    sid = s.json()["id"]
    assert Decimal(s.json()["amount"]) == Decimal("25.00")
    assert _net_weight(db_connection) == base_stock + Decimal("12.5")
    today_before = client.get("/api/settlements/today", headers=ADMIN).json()
    assert today_before["count"] >= 1

    ledger_before = client.get("/api/ledger", headers=ADMIN).json()
    led_exp = Decimal(ledger_before["month_paid"])
    led_rows = len(ledger_before["rows"])

    r = client.post(f"/api/settlements/{sid}/void", headers=ADMIN, json={"reason": "称错重"})
    assert r.status_code == 200, r.text
    assert r.json()["voided_at"] and r.json()["settlement_id"] == sid

    # 幂等防呆：重复红冲 422
    again = client.post(f"/api/settlements/{sid}/void", headers=ADMIN, json={"reason": "再来一次"})
    assert again.status_code == 422
    empty_reason = client.post(f"/api/settlements/{sid}/void", headers=ADMIN, json={"reason": "  "})
    assert empty_reason.status_code == 422

    assert _net_weight(db_connection) == base_stock
    today_after = client.get("/api/settlements/today", headers=ADMIN).json()
    assert Decimal(today_after["total"]) == Decimal(today_before["total"]) - Decimal("25.00")

    ledger_after = client.get("/api/ledger", headers=ADMIN).json()
    assert Decimal(ledger_after["today_expense"]) == Decimal(ledger_before["today_expense"]) - Decimal("25.00")
    assert Decimal(ledger_after["month_paid"]) == led_exp - Decimal("25.00")
    assert Decimal(ledger_after["month_cash_net"]) == Decimal(ledger_before["month_cash_net"]) + Decimal("25.00")
    assert len(ledger_after["rows"]) == led_rows - 1

    # 原结算留痕不物理删
    row = db_connection.get(Settlement, sid)
    assert row is not None and row.voided_at is not None and row.void_reason == "称错重"


def test_void_linked_pickup_order_returns_to_accepted_and_can_re_settle(client, db_connection):
    _clean_business(db_connection)
    cid, _ = _priced_ids(client)
    o = client.post("/api/orders", headers=USER, json={
        "type": "pickup", "address": "青山区 建设一路 1 号 · 张三 · 13800001234",
        "contact_phone": "13800001234", "items": [{"category_id": cid, "weight": "10"}],
        **_future_slot(),
    })
    assert o.status_code == 200, o.text
    oid = o.json()["id"]
    assert client.post(f"/api/admin/orders/{oid}/accept", headers=ADMIN).status_code == 200

    s = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": oid, "items": [{"category_id": cid, "weight": "11.5", "unit_price": "2.00"}],
        "method": "cash",
    })
    assert s.status_code == 200, s.text
    assert client.get(f"/api/orders/{oid}", headers=USER).json()["status"] == "done"

    r = client.post(f"/api/settlements/{s.json()['id']}/void", headers=ADMIN, json={"reason": "单价输错"})
    assert r.status_code == 200, r.text
    order_after = client.get(f"/api/orders/{oid}", headers=USER).json()
    assert order_after["status"] == "accepted" and order_after["done_at"] is None
    assert order_after["settled_amount"] is None

    board = client.get("/api/admin/orders/board", headers=ADMIN).json()
    assert oid in [x["id"] for x in board["accepted"]]
    assert oid not in [x["id"] for x in board["done_today"]]

    # 重新称重结算可用
    s2 = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": oid, "items": [{"category_id": cid, "weight": "11.8", "unit_price": "2.00"}],
        "method": "wechat_transfer",
    })
    assert s2.status_code == 200, s2.text
    assert client.get(f"/api/orders/{oid}", headers=USER).json()["settled_amount"] == "23.60"


def test_void_credit_settlement_reverses_debt_and_guards_partial_repay(client, db_connection):
    _clean_business(db_connection)
    db_connection.execute(delete(CreditRecord))
    cid, _ = _priced_ids(client)
    s = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "25", "unit_price": "2.00"}],
        "method": "credit", "contact_name": "老王", "contact_phone": "13800009999",
    })
    sid = s.json()["id"]
    lst = client.get("/api/admin/credits", headers=ADMIN).json()
    assert lst["customer_count"] == 1 and Decimal(lst["total_balance"]) == Decimal("50.00")

    r = client.post(f"/api/settlements/{sid}/void", headers=ADMIN, json={"reason": "付错方式"})
    assert r.status_code == 200, r.text
    lst2 = client.get("/api/admin/credits", headers=ADMIN).json()
    assert lst2["customer_count"] == 0 and Decimal(lst2["total_balance"]) == Decimal("0.00")
    # 不产生虚假的还款现金流入
    led = client.get("/api/ledger", headers=ADMIN).json()
    assert Decimal(led["month_repay"]) == Decimal("0.00")

    # 部分还款后冲销会产生负欠款 → 422 拦截且原账不动
    s2 = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": cid, "weight": "25", "unit_price": "2.00"}],
        "method": "credit", "contact_name": "老王", "contact_phone": "13800009999",
    })
    sid2 = s2.json()["id"]
    rep = client.post("/api/admin/credits/repay", headers=ADMIN, json={
        "customer_key": "p:13800009999", "amount": "20", "method": "cash",
    })
    assert rep.status_code == 200 and Decimal(rep.json()["balance"]) == Decimal("30.00")

    blocked = client.post(f"/api/settlements/{sid2}/void", headers=ADMIN, json={"reason": "误点"})
    assert blocked.status_code == 422
    still = client.get("/api/admin/credits", headers=ADMIN).json()
    assert Decimal(still["total_balance"]) == Decimal("30.00")
    assert db_connection.get(Settlement, sid2).voided_at is None


def test_void_mixed_batch_settlement_blocked(client, db_connection):
    _clean_business(db_connection)
    r = client.post("/api/admin/mixed-batches", headers=ADMIN, json={
        "total_weight": "20", "gross_amount": "60.00", "method": "cash",
        "idempotency_key": "mb-void-guard",
    })
    assert r.status_code == 200, r.text
    st = db_connection.scalar(select(Settlement).order_by(Settlement.id.desc()).limit(1))
    res = client.post(f"/api/settlements/{st.id}/void", headers=ADMIN, json={"reason": "称错"})
    assert res.status_code == 422 and "混装" in res.json()["detail"]


def test_change_password_rotates_sessions_and_updates_login(client, db_connection):
    admin_auth._login_failures.clear()
    base = dict(
        database_url=str(db_connection.get_bind().engine.url),
        admin_token="test-admin-token",
        session_secret="test-session-secret",
        admin_password="OldPass!234",
    )
    # 使用 conftest client 的 db 覆盖，另外钉 settings 以使用已知原密码
    from app.config import Settings, get_settings
    from app.main import app
    prev = app.dependency_overrides.get(get_settings)
    app.dependency_overrides[get_settings] = lambda: Settings(**base)
    try:
        login = client.post("/api/admin/auth/login", json={"password": "OldPass!234"})
        assert login.status_code == 200, login.text
        tok = login.json()["token"]
        H = {"X-Admin-Token": tok}
        assert client.get("/api/admin/orders/board", headers=H).status_code == 200

        # 未登录改密 401
        assert client.post("/api/admin/auth/change-password", json={"old_password": "OldPass!234", "new_password": "NewPass!567"}).status_code == 401
        # 错原密码 401
        assert client.post("/api/admin/auth/change-password", headers=H, json={"old_password": "wrong-pass", "new_password": "NewPass!567"}).status_code == 401
        # 弱密码 422
        assert client.post("/api/admin/auth/change-password", headers=H, json={"old_password": "OldPass!234", "new_password": "123"}).status_code == 422

        ok = client.post("/api/admin/auth/change-password", headers=H, json={"old_password": "OldPass!234", "new_password": "NewPass!567"})
        assert ok.status_code == 200, ok.text
        # 旧会话 token 立即失效；静态令牌仍可用；新密码可登录
        assert client.get("/api/admin/orders/board", headers=H).status_code == 401
        assert client.get("/api/admin/orders/board", headers=ADMIN).status_code == 200
        assert client.post("/api/admin/auth/login", json={"password": "OldPass!234"}).status_code == 401
        relog = client.post("/api/admin/auth/login", json={"password": "NewPass!567"})
        assert relog.status_code == 200, relog.text
        new_tok = relog.json()["token"]
        assert client.get("/api/admin/orders/board", headers={"X-Admin-Token": new_tok}).status_code == 200

    finally:
        if prev is None:
            app.dependency_overrides.pop(get_settings, None)
        else:
            app.dependency_overrides[get_settings] = prev
        admin_auth._login_failures.clear()


def test_estimate_pending_order_skips_weight_and_shows_pending_in_summary(client, db_connection):
    _clean_business(db_connection)
    cid, uid = _priced_ids(client)
    items = [{"category_id": cid}]  # 免估重：不填 weight
    if uid is not None:
        items.append({"category_id": uid, "quantity": 2})
    normal = client.post("/api/orders", headers=USER, json={
        "type": "pickup", "contact_phone": "13800001234", "address": "青山区测试路 1 号",
        "items": items, **_future_slot(),
    })
    assert normal.status_code == 422  # 未声明免估重时仍强制估重

    r = client.post("/api/orders", headers=USER, json={
        "type": "pickup", "contact_phone": "13800001234", "address": "青山区测试路 1 号",
        "estimate_pending": True, "items": items, **_future_slot(),
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["estimate_pending"] is True
    first = body["items"][0]
    assert first["weight"] is None and Decimal(first["amount"]) == Decimal("0.00")
    oid = body["id"]

    assert client.post(f"/api/admin/orders/{oid}/accept", headers=ADMIN).status_code == 200
    board = client.get("/api/admin/orders/board", headers=ADMIN).json()
    card = next(x for x in board["accepted"] if x["id"] == oid)
    assert "待称" in card["summary"] and card["estimate_pending"] is True
