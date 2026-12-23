"""0.24.0 刀4：管理端看板/历史结算字段与 CSV 导出。"""

from datetime import date, datetime, timedelta

from sqlalchemy import delete, select

from app.models.entities import (
    InventoryFlow,
    Order,
    OrderItem,
    Settlement,
    User,
)

ADMIN = {"X-Admin-Token": "test-admin-token"}
USER = {"Authorization": "Bearer mock-test-openid-export"}


def _future_slot_kwargs() -> dict:
    now = datetime.now()
    for label, hour in (("09:00–12:00", 9), ("14:00–17:00", 14), ("18:00–20:00", 18)):
        if now.hour < hour:
            return {"slot_date": date.today().isoformat(), "time_slot": label}
    return {"slot_date": (date.today() + timedelta(days=1)).isoformat(), "time_slot": "09:00–12:00"}


def _clear(db) -> None:
    db.execute(delete(InventoryFlow))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.flush()


def _seed_order(client, db, category_id: int, **extra) -> dict:
    payload = {"type": "dropoff", "items": [{"category_id": category_id, "weight": "5.00"}]}
    payload.update(extra)
    resp = client.post("/api/orders", headers=USER, json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_board_and_history_expose_settle_method_and_time(client, db_connection):
    from app.models.entities import Category

    _clear(db_connection)
    cat = db_connection.scalar(select(Category).where(Category.parent_id.isnot(None), Category.name != "混装暂存").limit(1))
    order = _seed_order(client, db_connection, cat.id)
    client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    st = client.post(
        "/api/settlements",
        headers=ADMIN,
        json={
            "order_id": order["id"],
            "items": [{"category_id": cat.id, "weight": "5"}],
            "method": "cash",
            "discount_amount": "0.32",
        },
    )
    assert st.status_code == 200, st.text

    board = client.get("/api/admin/orders/board", headers=ADMIN)
    assert board.status_code == 200
    done = [o for o in board.json()["done_today"] if o["id"] == order["id"]]
    assert done and done[0]["settle_method"] == "cash"
    assert done[0]["settled_at"]
    assert done[0]["discount_amount"] is not None

    hist = client.get("/api/admin/orders", params={"status": "done", "q": order["order_no"]}, headers=ADMIN)
    assert hist.status_code == 200
    item = hist.json()["items"][0]
    assert item["settle_method"] == "cash" and item["settled_at"]


def test_export_csv_requires_admin_and_filters_with_safe_cells(client, db_connection):
    from app.models.entities import Category

    _clear(db_connection)
    assert client.get("/api/admin/orders/export.csv").status_code == 401

    cat = db_connection.scalar(select(Category).where(Category.parent_id.isnot(None), Category.name != "混装暂存").limit(1))
    kept = _seed_order(client, db_connection, cat.id, contact_phone="13800001234", remark="=1+1 测试")
    cancelled = _seed_order(client, db_connection, cat.id, contact_phone="13900009999")
    client.post(f"/api/admin/orders/{cancelled['id']}/cancel", headers=ADMIN)

    resp = client.get("/api/admin/orders/export.csv", params={"status": "pending"}, headers=ADMIN)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers.get("content-disposition", "")
    raw = resp.content.decode("utf-8-sig")
    lines = [line for line in raw.splitlines() if line.strip()]
    assert "单号" in lines[0] and "联系电话" in lines[0]
    assert any(kept["order_no"] in line for line in lines[1:])
    assert all(cancelled["order_no"] not in line for line in lines[1:])
    # 防 Excel 公式注入：以 = 开头的用户文本必须加 ' 前缀
    assert "'=1+1" in raw

    by_q = client.get("/api/admin/orders/export.csv", params={"q": "13800001234"}, headers=ADMIN)
    assert kept["order_no"] in by_q.text
