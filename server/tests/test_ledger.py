from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Category,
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
USER = {"X-Openid": "test-openid-ledger"}


def _clear(db: Session) -> None:
    db.execute(delete(Sale))
    db.execute(delete(Settlement))
    db.execute(delete(OrderItem))
    db.execute(delete(Order))
    db.execute(delete(User).where(User.openid.like("test-openid-%")))
    db.execute(delete(PriceChangeLog))
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def _make_priced_category(db: Session, name: str, price: str) -> Category:
    parent = Category(name=f"测试流水大类-{name}", pricing_type="weight")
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


def test_ledger_merges_settlements_and_sales(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "流水纸板", "0.80")
    # 结算一笔支出（到店散客 5kg×0.80=4.00 现金）
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "items": [{"category_id": paper.id, "weight": "5"}], "method": "cash",
    })
    assert resp.status_code == 200, resp.text
    # 卖货一笔收入
    resp = client.post("/api/sales", headers=ADMIN, json={
        "amount": "1850.00", "memo": "卖给下游打包站（黄板纸 1.2 吨）", "method": "wechat_transfer",
    })
    assert resp.status_code == 200, resp.text

    body = client.get("/api/ledger", headers=ADMIN).json()
    assert body["today_expense"] == "4.00"
    assert body["today_income"] == "1850.00"
    assert body["month_net"] == "1846.00"
    # fixture 单事务内 func.now() 同值，跨表同刻次序不可断言（生产环境为微秒级真实时序）
    assert sorted(r["kind"] for r in body["rows"]) == ["expense", "income"]
    by_kind = {r["kind"]: r for r in body["rows"]}
    expense = by_kind["expense"]
    assert expense["memo"].startswith("到店散客")
    assert "流水纸板" in expense["memo"]
    assert expense["amount"] == "4.00", "金额恒正，方向由 kind 表达"
    assert expense["method"] == "cash"
    income = by_kind["income"]
    assert income["memo"].startswith("卖给下游")
    assert income["method"] == "wechat_transfer"


def test_ledger_pickup_memo_uses_address_head(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "上门纸板", "0.80")
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup",
        "address": "青山区 建设一路 128 号 3 栋 502 · 陈女士 13800003721",
        "time_slot": "今天下午 14:00–17:00",
        "items": [{"category_id": paper.id, "weight": "5"}],
    })
    order = resp.json()
    client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"],
        "items": [{"category_id": paper.id, "weight": "4.5"}],
        "method": "wechat_transfer",
    })
    assert resp.status_code == 200, resp.text

    body = client.get("/api/ledger", headers=ADMIN).json()
    memo = body["rows"][0]["memo"]
    assert "上门纸板" in memo
    assert "· 青山区 建设一路 128 号 3 栋 502" in memo
    assert "陈女士" not in memo, "客户信息不进摘要"


def test_ledger_week_series_and_month_boundary(client, db_connection):
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "边界纸板", "0.80")
    order = Order(type="walkin", status="done", user_id=None, order_no="R-OLD")
    db_connection.add(order)
    db_connection.flush()
    yesterday = datetime.now() - timedelta(days=1)
    db_connection.add(Settlement(
        order_id=order.id, method="cash", amount=Decimal("4.00"), created_at=yesterday,
    ))
    last_month = datetime.combine(date.today().replace(day=1) - timedelta(days=1), time(12))
    db_connection.add(Sale(amount=Decimal("999.00"), memo="上月卖货", method="cash", created_at=last_month))
    db_connection.add(Sale(amount=Decimal("100.00"), memo="今天卖货", method="cash"))
    db_connection.flush()

    body = client.get("/api/ledger", headers=ADMIN).json()
    assert body["today_expense"] == "0.00"
    assert body["today_income"] == "100.00"
    assert body["month_net"] == "96.00", "上月 999 不计入本月净额"
    labels = [w["label"] for w in body["week"]]
    assert labels[0] == "周一"
    assert labels[-1] == "今天"
    assert len(body["week"]) == date.today().isoweekday(), "ISO 周一至今"
    assert body["week"][-1]["income"] == "100.00"
    if date.today().isoweekday() > 1:
        assert body["week"][-2]["expense"] == "4.00"


def test_ledger_rows_limit_and_admin_required(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/ledger").status_code == 401
    body = client.get("/api/ledger", headers=ADMIN).json()
    assert body["rows"] == []
    assert body["today_expense"] == "0.00"
    assert body["month_net"] == "0.00"
