from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Category,
    InventoryFlow,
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
USER = {"Authorization": "Bearer mock-test-openid-ledger"}


def _clear(db: Session) -> None:
    # 0.15.0：inventory_flows 对 sales/settlements 有外键，必须先删流水再删主单
    db.execute(delete(InventoryFlow))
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
        "time_slot": "明天上午 9:00–12:00", "contact_phone": "13800003721",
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


def test_ledger_memo_without_separator_hides_contact(client, db_connection):
    """客户没按 · 分隔填写时，不得把整段自由文本（含姓名电话）带进摘要。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "无分隔纸板", "0.80")
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup",
        "address": "建设一路128号3栋502 陈女士 13800003721",
        "time_slot": "明天上午 9:00–12:00", "contact_phone": "13800003721",
        "items": [{"category_id": paper.id, "weight": "5"}],
    })
    order = resp.json()
    client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"],
        "items": [{"category_id": paper.id, "weight": "4.5"}],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text

    body = client.get("/api/ledger", headers=ADMIN).json()
    memo = body["rows"][0]["memo"]
    assert "上门收货" in memo
    assert "13800003721" not in memo
    assert "陈女士" not in memo


def test_ledger_rows_include_history_beyond_windows(client, db_connection):
    """流水行取全历史最近 100 条：周/月窗口外的旧账不得被截掉。"""
    _clear(db_connection)
    old_day = datetime.combine(date.today().replace(day=1) - timedelta(days=2), time(12))
    db_connection.add(Sale(amount=Decimal("620.00"), memo="窗口前旧卖货", method="cash", created_at=old_day))
    db_connection.add(Sale(amount=Decimal("100.00"), memo="今天卖货", method="cash"))
    db_connection.flush()

    body = client.get("/api/ledger", headers=ADMIN).json()
    memos = [r["memo"] for r in body["rows"]]
    assert "窗口前旧卖货" in memos
    assert "今天卖货" in memos
    assert body["today_income"] == "100.00", "汇总仍只看今日"
    assert body["month_net"] == "100.00", "汇总仍只看本月"


def test_ledger_counts_settlement_without_order(client, db_connection):
    """无关联订单的结算也是支出：列表、今日汇总、周图都不得丢。"""
    _clear(db_connection)
    db_connection.add(Settlement(order_id=None, method="cash", amount=Decimal("25.00")))
    db_connection.flush()

    body = client.get("/api/ledger", headers=ADMIN).json()
    assert body["today_expense"] == "25.00"
    assert len(body["rows"]) == 1
    assert body["rows"][0]["kind"] == "expense"
    assert body["rows"][0]["amount"] == "25.00"
    assert body["week"][-1]["expense"] == "25.00"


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
    yesterday_same_month = yesterday.date().month == date.today().month
    expected_net = "96.00" if yesterday_same_month else "100.00"
    assert body["month_net"] == expected_net, "上月 999 不计入；月初时昨日支出也在上月"
    labels = [w["label"] for w in body["week"]]
    if date.today().isoweekday() > 1:
        assert labels[0] == "周一"
        assert body["week"][-2]["expense"] == "4.00" if yesterday_same_month else True
    assert labels[-1] == "今天"
    assert len(body["week"]) == date.today().isoweekday(), "ISO 周一至今"
    assert body["week"][-1]["income"] == "100.00"


def test_ledger_rows_limit_and_admin_required(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/ledger").status_code == 401
    body = client.get("/api/ledger", headers=ADMIN).json()
    assert body["rows"] == []
    assert body["today_expense"] == "0.00"
    assert body["month_net"] == "0.00"


def test_ledger_memo_head_with_phone_run_falls_back(client, db_connection):
    """地址正文里粘了整段联系信息时，addressLine 拼接的 · 不得绕过隐私兜底：
    摘要头含 ≥7 位连续数字（手机号）即回退「上门收货」。"""
    _clear(db_connection)
    paper = _make_priced_category(db_connection, "粘号纸板", "0.80")
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup",
        "address": "建设一路128号3栋502 陈女士 13800003721 · 陈女士 · 13800003721",
        "time_slot": "明天上午 9:00–12:00", "contact_phone": "13800003721",
        "items": [{"category_id": paper.id, "weight": "5"}],
    })
    order = resp.json()
    client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    resp = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"],
        "items": [{"category_id": paper.id, "weight": "4.5"}],
        "method": "cash",
    })
    assert resp.status_code == 200, resp.text

    body = client.get("/api/ledger", headers=ADMIN).json()
    memo = body["rows"][0]["memo"]
    assert "上门收货" in memo
    assert "13800003721" not in memo
    assert "陈女士" not in memo


# ---------- 0.18.0：台账日期/类型筛选 + 分页 + CSV 导出 ----------


def test_ledger_date_range_and_kind_filters(client, db_connection):
    _clear(db_connection)
    today = date.today()
    for i, (days_ago, memo) in enumerate([
        (0, "今天卖货"), (0, "今天卖货第二笔"), (3, "三天前卖货"), (8, "八天前卖货"),
    ]):
        db_connection.add(Sale(
            amount=Decimal("100.00"), memo=memo, method="cash",
            created_at=datetime.combine(today - timedelta(days=days_ago), time(12, i)),
        ))
    db_connection.add(Settlement(
        order_id=None, amount=Decimal("40.00"), method="cash",
        created_at=datetime.combine(today, time(9, 0)),
    ))
    db_connection.flush()

    body = client.get("/api/ledger", headers=ADMIN).json()
    assert body["total"] == 5 and len(body["rows"]) == 5
    assert body["today_income"] == "200.00" and body["today_expense"] == "40.00"

    # 含首尾整天：3 天前 12:00 应被 date_to 当天覆盖
    d3 = (today - timedelta(days=3)).isoformat()
    filtered = client.get(f"/api/ledger?date_from={d3}&date_to={d3}", headers=ADMIN).json()
    assert filtered["total"] == 1 and filtered["rows"][0]["memo"] == "三天前卖货"
    assert filtered["today_income"] == "200.00", "汇总卡不受筛选影响"

    income_only = client.get("/api/ledger?kind=income&page_size=2", headers=ADMIN).json()
    assert income_only["total"] == 4 and len(income_only["rows"]) == 2
    assert all(r["kind"] == "income" for r in income_only["rows"])

    expense_only = client.get("/api/ledger?kind=expense", headers=ADMIN).json()
    assert expense_only["total"] == 1 and expense_only["rows"][0]["kind"] == "expense"


def test_ledger_invalid_date_range_and_bad_date_422(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/ledger?date_from=2026-12-10&date_to=2026-12-01", headers=ADMIN).status_code == 422
    assert client.get("/api/ledger/export.csv?date_from=2026-12-10&date_to=2026-12-01", headers=ADMIN).status_code == 422
    assert client.get("/api/ledger?date_from=not-a-date", headers=ADMIN).status_code == 422
    assert client.get("/api/ledger?kind=bogus", headers=ADMIN).status_code == 422


def test_ledger_pagination_merges_across_tables(client, db_connection):
    _clear(db_connection)
    base = datetime.combine(date.today(), time(10, 0))
    for i in range(25):
        ts = base + timedelta(minutes=i)
        if i % 2 == 0:
            db_connection.add(Sale(amount=Decimal("10.00"), memo=f"卖货{i:02d}", method="cash", created_at=ts))
        else:
            db_connection.add(Settlement(order_id=None, amount=Decimal("5.00"), method="cash", created_at=ts))
    db_connection.flush()

    seen: list[str] = []
    for page in (1, 2, 3):
        body = client.get(f"/api/ledger?page={page}&page_size=10", headers=ADMIN).json()
        assert body["total"] == 25 and body["page"] == page
        seen.extend(r["memo"] for r in body["rows"])
    assert len(seen) == 25
    assert sum(1 for m in seen if m.startswith("卖货")) == 13
    assert seen.count("收货付款 · 无关联订单") == 12
    assert seen[0].endswith("24") and seen[1] == "收货付款 · 无关联订单"


def test_ledger_export_csv_bom_formula_guard_and_filters(client, db_connection):
    _clear(db_connection)
    assert client.get("/api/ledger/export.csv").status_code == 401
    db_connection.add(Sale(
        amount=Decimal("88.50"), memo='=HYPERLINK("http://evil"),"引号"\n换行',
        method="wechat_transfer",
    ))
    db_connection.add(Sale(amount=Decimal("12.00"), memo="正常卖货", method="cash"))
    db_connection.add(Settlement(order_id=None, amount=Decimal("30.00"), method="cash"))
    db_connection.flush()

    resp = client.get("/api/ledger/export.csv?kind=income", headers=ADMIN)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert resp.content.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM 供 Excel 识别中文"
    text = resp.content.decode("utf-8-sig")
    assert "收货付款" not in text, "kind=income 不应导出支出"
    assert "'=HYPERLINK" in text, "公式注入前缀单引号"
    assert "88.50" in text and "12.00" in text
    assert '""引号""' in text, "RFC-4180 引号转义"


def test_ledger_tie_breaker_max_date_and_future_summary_exclusion(client, db_connection):
    _clear(db_connection)
    today = date.today()
    base = datetime.combine(today, time(10, 0))
    db_connection.add(Sale(amount=Decimal("10.00"), memo="早卖货", method="cash", created_at=base))
    db_connection.add(Settlement(order_id=None, amount=Decimal("20.00"), method="cash", created_at=base))
    db_connection.add(Sale(amount=Decimal("30.00"), memo="晚卖货", method="cash", created_at=base))
    # 明日回填单不得进入今日/本月/本周汇总与今日结算摘要
    tomorrow_noon = datetime.combine(today + timedelta(days=1), time(12, 0))
    db_connection.add(Settlement(order_id=None, amount=Decimal("999.00"), method="cash", created_at=tomorrow_noon))
    db_connection.add(Sale(amount=Decimal("888.00"), memo="明日卖货", method="cash", created_at=tomorrow_noon))
    db_connection.flush()

    body = client.get(f"/api/ledger?date_from={today}&date_to={today}", headers=ADMIN).json()
    assert [r["memo"] for r in body["rows"][:3]] == [
        "收货付款 · 无关联订单", "晚卖货", "早卖货",
    ], "同时间戳按 kind ASC（expense 先于 income）、ref_id DESC"
    assert body["today_expense"] == "20.00" and body["today_income"] == "40.00"
    assert body["month_net"] == "20.00"

    summary = client.get("/api/settlements/today", headers=ADMIN).json()
    assert summary["count"] == 1 and summary["total"] == "20.00"

    # 最大可表示结束日期不得 OverflowError
    assert client.get("/api/ledger?date_to=9999-12-31", headers=ADMIN).status_code == 200
    assert client.get("/api/ledger/export.csv?date_to=9999-12-31", headers=ADMIN).status_code == 200

    # 地址头夹带空格/连字符分隔手机号同样回退脱敏
    paper = _make_priced_category(db_connection, "脱敏纸板", "0.80")
    resp = client.post("/api/orders", headers=USER, json={
        "type": "pickup", "time_slot": "明天上午 9:00–12:00", "contact_phone": "13800003721",
        "address": "梧桐里 12 号 138-0000-0000 张先生 · 三单元",
        "items": [{"category_id": paper.id, "weight": "1"}],
    })
    order = resp.json()
    client.post(f"/api/admin/orders/{order['id']}/accept", headers=ADMIN)
    client.post("/api/settlements", headers=ADMIN, json={
        "order_id": order["id"], "items": [{"category_id": paper.id, "weight": "1"}], "method": "cash",
    })
    memos = [r["memo"] for r in client.get("/api/ledger?kind=expense", headers=ADMIN).json()["rows"]]
    assert any("上门收货" in m for m in memos)
    assert all("138" not in m and "张先生" not in m for m in memos)
