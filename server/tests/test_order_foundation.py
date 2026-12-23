"""0.22.0 下单手机号/真实时段/核销码/时间戳/历史查询/改期/mine 筛选分页/抹零地基。"""
import re
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.entities import Category, Order, PriceItem, PriceList, User

H = {"Authorization": "Bearer mock-order-foundation-user"}
ADMIN = {"X-Admin-Token": "test-admin-token"}


def _future_slot(now: datetime | None = None) -> tuple[str, str]:
    now = now or datetime.now()
    for label, hour in (("09:00–12:00", 9), ("14:00–17:00", 14), ("18:00–20:00", 18)):
        if now.hour < hour:
            return date.today().isoformat(), label
    return (date.today() + timedelta(days=1)).isoformat(), "09:00–12:00"


def _past_slot() -> tuple[str, str]:
    # 昨天任意档必然已过，测试在任何小时运行都确定
    return (date.today() - timedelta(days=1)).isoformat(), "09:00–12:00"


def _paper(db) -> Category:
    parent = Category(name="地基测试纸类", pricing_type="weight")
    db.add(parent)
    db.flush()
    cat = Category(name="地基纸板", parent_id=parent.id, pricing_type="weight", unit="kg")
    db.add(cat)
    db.flush()
    pl = db.scalar(select(PriceList).where(PriceList.effective_date == date.today().isoformat()))
    if pl is None:
        pl = PriceList(effective_date=date.today().isoformat())
        db.add(pl)
        db.flush()
    db.add(PriceItem(price_list_id=pl.id, category_id=cat.id, unit_price="0.80", unit="kg"))
    db.flush()
    return cat


def test_pickup_requires_valid_phone_and_enforces_real_future_slot(client, db_connection):
    cat = _paper(db_connection)
    sd, label = _future_slot()
    # 无手机号（地址里也没有、用户也没留过）→ 422
    r0 = client.post("/api/orders", headers=H, json={
        "type": "pickup", "slot_date": sd, "time_slot": label,
        "address": "青山区建设一路1号", "items": [{"category_id": cat.id, "weight": "10"}],
    })
    assert r0.status_code == 422, r0.text

    # 非法手机号 → 422
    r1 = client.post("/api/orders", headers=H, json={
        "type": "pickup", "slot_date": sd, "time_slot": label, "contact_phone": "12345",
        "address": "青山区建设一路1号", "items": [{"category_id": cat.id, "weight": "10"}],
    })
    assert r1.status_code == 422

    # 过期时段（昨天）→ 422「已过」
    pd, plabel = _past_slot()
    r2 = client.post("/api/orders", headers=H, json={
        "type": "pickup", "slot_date": pd, "time_slot": plabel, "contact_phone": "13857128890",
        "address": "青山区建设一路1号", "items": [{"category_id": cat.id, "weight": "10"}],
    })
    assert r2.status_code == 422 and "已过" in r2.json()["detail"]

    # 非白名单时段标签 → 422
    r3 = client.post("/api/orders", headers=H, json={
        "type": "pickup", "slot_date": sd, "time_slot": "随便什么时候", "contact_phone": "13857128890",
        "address": "青山区建设一路1号", "items": [{"category_id": cat.id, "weight": "10"}],
    })
    assert r3.status_code == 422

    ok = client.post("/api/orders", headers=H, json={
        "type": "pickup", "slot_date": sd, "time_slot": label,
        "contact_name": "王女士", "contact_phone": "13857128890", "remark": "纸箱放一楼",
        "address": "青山区建设一路1号", "items": [{"category_id": cat.id, "weight": "12.5"}],
    })
    assert ok.status_code == 200, ok.text
    b = ok.json()
    assert b["contact_phone"] == "13857128890" and b["contact_name"] == "王女士"
    assert b["remark"] == "纸箱放一楼" and b["slot_date"] == sd
    assert re.fullmatch(r"\d{6}", b["verify_code"])
    assert b["accepted_at"] is None and b["done_at"] is None and b["cancelled_at"] is None

    # 首次手机号回写到用户资料，下一单可省略显式 contact_phone（从用户最近手机号兜底）
    u = db_connection.scalar(select(User).where(User.openid == "mock-order-foundation-user"))
    assert u is not None and u.phone == "13857128890"
    ok2 = client.post("/api/orders", headers=H, json={
        "type": "pickup", "slot_date": sd, "time_slot": label,
        "address": "青山区建设一路2号", "items": [{"category_id": cat.id, "weight": "5"}],
    })
    assert ok2.status_code == 200 and ok2.json()["contact_phone"] == "13857128890"

    # 送到站单也带 6 位核销码（报码核对场景）
    d = client.post("/api/orders", headers=H, json={
        "type": "dropoff", "items": [{"category_id": cat.id, "weight": "3"}],
    })
    assert d.status_code == 200 and re.fullmatch(r"\d{6}", d.json()["verify_code"])


def test_legacy_slot_string_accepted_when_valid_and_future(client, db_connection):
    cat = _paper(db_connection)
    ok = client.post("/api/orders", headers=H, json={
        "type": "pickup", "time_slot": "明天上午 9:00–12:00", "contact_phone": "13600001111",
        "address": "阳光花园 1 栋", "items": [{"category_id": cat.id, "weight": "8"}],
    })
    assert ok.status_code == 200, ok.text
    assert ok.json()["time_slot"] == "明天上午 9:00–12:00"
    assert ok.json()["slot_date"] == (date.today() + timedelta(days=1)).isoformat()


def test_status_timestamps_history_filters_pagination_and_reslot(client, db_connection):
    cat = _paper(db_connection)
    sd, label = _future_slot()
    ids = []
    for i in range(3):
        r = client.post("/api/orders", headers=H, json={
            "type": "dropoff", "contact_phone": f"1380000000{i}",
            "remark": f"备注-{i}", "items": [{"category_id": cat.id, "weight": "2"}],
        })
        assert r.status_code == 200
        ids.append(r.json()["id"])

    # 第 0 单：接单 → 称重抹零结算 → 时间戳与抹零字段齐全
    acc = client.post(f"/api/admin/orders/{ids[0]}/accept", headers=ADMIN)
    assert acc.status_code == 200 and acc.json()["accepted_at"] is not None
    st = client.post("/api/settlements", headers=ADMIN, json={
        "order_id": ids[0], "items": [{"category_id": cat.id, "weight": "2", "unit_price": "1.00"}],
        "method": "cash", "discount_amount": "0.50", "remark": "凑整抹零",
    })
    assert st.status_code == 200 and st.json()["amount"] == "1.50", st.text
    detail = client.get(f"/api/orders/{ids[0]}", headers=H).json()
    assert detail["done_at"] is not None and detail["accepted_at"] is not None
    assert detail["settled_amount"] == "1.50" and detail["discount_amount"] == "0.50"
    assert detail["gross_amount"] == "2.00"

    # 第 1 单：站长改期为结构化日期+时段；过期改期 422
    tm = (date.today() + timedelta(days=1)).isoformat()
    rs = client.put(f"/api/admin/orders/{ids[1]}/slot", headers=ADMIN,
                    json={"slot_date": tm, "time_slot": "14:00–17:00"})
    assert rs.status_code == 200 and rs.json()["slot_date"] == tm
    rs_past = client.put(f"/api/admin/orders/{ids[1]}/slot", headers=ADMIN,
                         json={"slot_date": (date.today() - timedelta(days=2)).isoformat(), "time_slot": "14:00–17:00"})
    assert rs_past.status_code == 422

    # 第 2 单：取消 → cancelled_at
    can = client.post(f"/api/admin/orders/{ids[2]}/cancel", headers=ADMIN)
    assert can.status_code == 200 and can.json()["cancelled_at"] is not None

    # 历史查询：状态筛选 / 电话搜索 / 分页 / date_from+date_to
    hc = client.get("/api/admin/orders", headers=ADMIN, params={"status": "cancelled", "page_size": 50})
    assert hc.status_code == 200
    hb = hc.json()
    assert hb["total"] >= 1 and all(i["status"] == "cancelled" for i in hb["items"])
    assert any(i["id"] == ids[2] for i in hb["items"])

    hq = client.get("/api/admin/orders", headers=ADMIN, params={"q": "13800000001"})
    assert hq.status_code == 200 and [i["id"] for i in hq.json()["items"]] == [ids[1]]

    hp = client.get("/api/admin/orders", headers=ADMIN, params={"page": 1, "page_size": 2})
    assert hp.status_code == 200 and len(hp.json()["items"]) == 2 and hp.json()["total"] >= 3

    hd = client.get("/api/admin/orders", headers=ADMIN,
                    params={"date_from": date.today().isoformat(), "date_to": date.today().isoformat()})
    assert hd.status_code == 200 and all(ids_x in [i["id"] for i in hd.json()["items"]] for ids_x in ids)

    # 未登录 401
    assert client.get("/api/admin/orders").status_code == 401

    # 看板卡片带联系信息与核销码
    board = client.get("/api/admin/orders/board", headers=ADMIN).json()
    card = next(c for c in board["pending"] if c["id"] == ids[1])
    assert card["contact_phone"] == "13800000001" and re.fullmatch(r"\d{6}", card["verify_code"])

    # 小程序 mine 筛选分页：默认全量兼容，status/page 参数生效
    mine_all = client.get("/api/orders/mine", headers=H).json()
    assert mine_all["total"] == len(mine_all["items"])
    mine_c = client.get("/api/orders/mine", headers=H, params={"status": "cancelled"}).json()
    assert any(i["id"] == ids[2] for i in mine_c["items"])
    assert all(i["status"] == "cancelled" for i in mine_c["items"])
    mine_p = client.get("/api/orders/mine", headers=H, params={"page": 1, "page_size": 1}).json()
    assert len(mine_p["items"]) == 1 and mine_p["total"] == mine_all["total"]


def test_user_profile_and_address_split_phone(client, db_connection):
    p0 = client.get("/api/user/profile", headers=H)
    assert p0.status_code == 200
    up = client.put("/api/user/profile", headers=H, json={"nickname": "王女士", "phone": "13857128890"})
    assert up.status_code == 200 and up.json()["phone"] == "13857128890"
    assert client.get("/api/user/profile", headers=H).json()["nickname"] == "王女士"
    assert client.put("/api/user/profile", headers=H, json={"phone": "999"}).status_code == 422
    assert client.get("/api/user/profile").status_code == 401

    a1 = client.post("/api/addresses", headers=H, json={
        "tag": "家", "text": "青山区建设一路128号3栋502", "contact_name": "王女士", "phone": "13857128890",
    })
    assert a1.status_code == 200 and a1.json()["phone"] == "13857128890" and a1.json()["contact_name"] == "王女士"
    aid = a1.json()["id"]

    # 旧 contact 单字段兼容自动拆出手机号
    a2 = client.post("/api/addresses", headers=H, json={
        "tag": "公司", "text": "建设二路9号", "contact": "李先生 13712345678",
    })
    assert a2.status_code == 200 and a2.json()["phone"] == "13712345678" and "李先生" in a2.json()["contact_name"]

    # 更新与校验
    upd = client.put(f"/api/addresses/{aid}", headers=H, json={"tag": "家", "text": "青山区建设一路128号3栋502", "contact_name": "王女士", "phone": "13900009999"})
    assert upd.status_code == 200 and upd.json()["phone"] == "13900009999"
    assert client.post("/api/addresses", headers=H, json={
        "tag": "错", "text": "某址", "contact_name": "张三", "phone": "123",
    }).status_code == 422
