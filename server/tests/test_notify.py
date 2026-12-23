import logging

from sqlalchemy import func, select

from app.config import Settings, get_settings
from app.main import app
from app.models.entities import NotificationLog, PushSubscription, User
from app.services import notify

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _base_settings() -> Settings:
    return app.dependency_overrides[get_settings]()


def _override_settings(monkeypatch, **kwargs):
    s = _base_settings().model_copy(update={
        "wechat_appid": "wx-test-appid", "wechat_secret": "top-secret-value-never-log",
        **kwargs,
    })
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: s)
    return s


def _pickup_order(client, phone="13811112222") -> dict:
    cid = next(i["category_id"] for i in client.get("/api/prices/today").json()["items"] if i["pricing_type"] == "weight")
    resp = client.post("/api/orders", headers={"Authorization": "Bearer mock-notify-user-1"}, json={
        "type": "pickup", "address": "青山小区 1 栋", "slot_date": None, "time_slot": None,
        "contact_phone": phone, "items": [{"category_id": cid, "weight": "5"}],
    })
    if resp.status_code != 200:
        # 兼容严格时段校验：用未来日期
        from datetime import date, timedelta
        resp = client.post("/api/orders", headers={"Authorization": "Bearer mock-notify-user-1"}, json={
            "type": "pickup", "address": "青山小区 1 栋",
            "slot_date": (date.today() + timedelta(days=1)).isoformat(), "time_slot": "09:00–12:00",
            "contact_phone": phone, "items": [{"category_id": cid, "weight": "5"}],
        })
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_templates_missing_writes_skipped_and_never_calls_network(client, db_connection, monkeypatch):
    _override_settings(monkeypatch, wechat_tpl_accept="", wechat_tpl_reslot="", wechat_tpl_done="")

    def forbidden(*a, **k):
        raise AssertionError("模板未配置绝不可外呼")

    monkeypatch.setattr(notify, "_transport", forbidden)
    o = _pickup_order(client)
    assert client.post(f"/api/admin/orders/{o['id']}/accept", headers=ADMIN).status_code == 200
    from datetime import date, timedelta
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert client.put(f"/api/admin/orders/{o['id']}/slot", headers=ADMIN, json={
        "slot_date": tomorrow, "time_slot": "14:00–17:00",
    }).status_code == 200

    logs = db_connection.scalars(select(NotificationLog).where(NotificationLog.order_id == o["id"])).all()
    by_kind = {(l.template_type, l.status) for l in logs}
    assert ("accept", "skipped") in by_kind and ("reslot", "skipped") in by_kind
    assert all("模板未配置" in (l.detail or "") for l in logs)


def test_accept_sends_deducts_quota_and_site_exposes_templates(client, db_connection, monkeypatch):
    _override_settings(monkeypatch, wechat_tpl_accept="TPL_ACCEPT_X", wechat_tpl_reslot="TPL_RESLOT_Y", wechat_tpl_done="TPL_DONE_Z")
    site = client.get("/api/site").json()
    assert site["wechat_tpl_accept"] == "TPL_ACCEPT_X" and site["wechat_tpl_reslot"] == "TPL_RESLOT_Y"

    o = _pickup_order(client)
    from app.models.entities import Order
    uid = db_connection.get(Order, o["id"]).user_id
    db_connection.add(PushSubscription(user_id=uid, template_id="TPL_ACCEPT_X", quota=2))
    db_connection.flush()

    calls = []

    def fake_transport(url, payload=None, method="GET"):
        calls.append((url, payload, method))
        if "token" in url and "subscribe" not in url:
            return {"access_token": "tok-abc", "expires_in": 7200}
        return {"errcode": 0, "errmsg": "ok"}

    monkeypatch.setattr(notify, "_transport", fake_transport)
    notify._token_cache["token"] = ""
    notify._token_cache["expires_at"] = 0.0

    assert client.post(f"/api/admin/orders/{o['id']}/accept", headers=ADMIN).status_code == 200
    # 再触发一次内部函数模拟重复事件：同一 dedup 不重发
    notify.send_order_event(db_connection, o["id"], "accept", settings=_base_settings())
    db_connection.expire_all()
    sub = db_connection.scalar(select(PushSubscription).where(PushSubscription.template_id == "TPL_ACCEPT_X"))
    assert sub.quota == 1
    sent = db_connection.scalars(select(NotificationLog).where(
        NotificationLog.order_id == o["id"], NotificationLog.status == "sent")).all()
    assert len(sent) == 1
    send_calls = [c for c in calls if "subscribe/send" in c[0]]
    assert len(send_calls) == 1


def test_no_quota_skips_and_43101_failure_zeroes_quota(client, db_connection, monkeypatch, caplog):
    s = _override_settings(monkeypatch, wechat_tpl_accept="TPL_NO_QUOTA")
    monkeypatch.setattr(notify, "_transport", lambda *a, **k: (_ for _ in ()).throw(AssertionError("无额度不外呼")))
    o = _pickup_order(client)
    assert client.post(f"/api/admin/orders/{o['id']}/accept", headers=ADMIN).status_code == 200
    log = db_connection.scalar(select(NotificationLog).where(NotificationLog.order_id == o["id"]))
    assert log.status == "skipped" and "额度" in (log.detail or "")

    # 43101 用户拒收：写 failed、额度清零、不影响主事务
    o2 = _pickup_order(client)
    from app.models.entities import Order
    uid2 = db_connection.get(Order, o2["id"]).user_id
    db_connection.add(PushSubscription(user_id=uid2, template_id="TPL_NO_QUOTA", quota=3))
    db_connection.flush()

    def refuse_transport(url, payload=None, method="GET"):
        if "subscribe/send" in url:
            return {"errcode": 43101, "errmsg": "user refuse to accept the msg"}
        return {"access_token": "tok-xyz", "expires_in": 7200}

    monkeypatch.setattr(notify, "_transport", refuse_transport)
    notify._token_cache["token"] = ""
    notify._token_cache["expires_at"] = 0.0
    with caplog.at_level(logging.DEBUG):
        assert client.post(f"/api/admin/orders/{o2['id']}/accept", headers=ADMIN).status_code == 200
    db_connection.expire_all()
    sub = db_connection.scalar(select(PushSubscription).where(
        PushSubscription.user_id == uid2, PushSubscription.template_id == "TPL_NO_QUOTA"))
    assert sub.quota == 0
    log2 = db_connection.scalar(select(NotificationLog).where(NotificationLog.order_id == o2["id"]))
    assert log2.status == "failed" and "43101" in (log2.detail or "")
    assert s.wechat_secret not in caplog.text and s.wechat_secret not in (log2.detail or "")


def test_access_token_cache_and_subscribe_endpoint(client, db_connection, monkeypatch):
    s = _override_settings(monkeypatch, wechat_tpl_accept="TPL_SUB_A", wechat_tpl_reslot="TPL_SUB_B")
    calls = []

    def fake_token_transport(url, payload=None, method="GET"):
        calls.append(url)
        return {"access_token": f"tok-{len(calls)}", "expires_in": 7200}

    monkeypatch.setattr(notify, "_transport", fake_token_transport)
    notify._token_cache["token"] = ""
    notify._token_cache["expires_at"] = 0.0
    t1 = notify.get_access_token(s)
    t2 = notify.get_access_token(s)
    assert t1 == t2 == "tok-1" and len(calls) == 1
    # 距过期不足 300s 立即刷新
    notify._token_cache["expires_at"] = notify.time.time() + 100
    t3 = notify.get_access_token(s)
    assert t3 == "tok-2" and len(calls) == 2

    u_headers = {"Authorization": "Bearer mock-notify-sub-user"}
    assert client.post("/api/notify/subscribe", json={"results": {}}).status_code == 401
    r = client.post("/api/notify/subscribe", headers=u_headers, json={
        "results": {"TPL_SUB_A": "accept", "TPL_SUB_B": "reject", "TPL_UNKNOWN": "accept"},
    })
    assert r.status_code == 200, r.text
    r2 = client.post("/api/notify/subscribe", headers=u_headers, json={"results": {"TPL_SUB_A": "accept"}})
    assert r2.status_code == 200
    user = db_connection.scalar(select(User).where(User.openid == "mock-notify-sub-user"))
    sub = db_connection.scalar(select(PushSubscription).where(
        PushSubscription.user_id == user.id, PushSubscription.template_id == "TPL_SUB_A"))
    assert sub.quota == 2
    assert db_connection.scalar(select(func.count(PushSubscription.id)).where(
        PushSubscription.user_id == user.id)) == 1
