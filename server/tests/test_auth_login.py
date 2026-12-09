"""真实微信登录（0.13.0）：POST /api/auth/login 为纯凭证交换 + mock 登录闸。

- 未配置 WECHAT_APPID/WECHAT_SECRET → 503
- 微信 errcode 40029/40163/45011 → 422（凭证类，客户端可重试）；其余 errcode/网络错 → 502
- 成功只回 {openid}：session_key 不落库不进响应；端点零写库副作用（建档在 get_current_user 首访）
- mock- 前缀 openid 受 settings.mock_login_enabled 闸控（生产 .env 置 false）
"""
from app.config import Settings, get_settings
from app.main import app


def _settings_with_wechat() -> Settings:
    return Settings(
        database_url="postgresql://x:x@localhost/x",
        wechat_appid="wx-test",
        wechat_secret="secret-test",
    )


def test_login_503_when_not_configured(client, db_connection, monkeypatch):
    # conftest 默认 Settings 无微信凭据
    resp = client.post("/api/auth/login", json={"code": "any"})
    assert resp.status_code == 503, resp.text
    assert "凭据" in resp.json()["detail"]


def test_login_422_on_retryable_errcode(client, db_connection, monkeypatch):
    app.dependency_overrides[get_settings] = _settings_with_wechat
    try:
        monkeypatch.setattr(
            "app.routers.auth._exchange",
            lambda appid, secret, code: {"errcode": 40029, "errmsg": "invalid code"},
        )
        resp = client.post("/api/auth/login", json={"code": "bad"})
        assert resp.status_code == 422, resp.text
        assert "invalid code" in resp.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_login_502_on_other_errcode_and_network_error(client, db_connection, monkeypatch):
    import httpx

    app.dependency_overrides[get_settings] = _settings_with_wechat
    try:
        monkeypatch.setattr(
            "app.routers.auth._exchange",
            lambda appid, secret, code: {"errcode": -1, "errmsg": "system busy"},
        )
        assert client.post("/api/auth/login", json={"code": "x"}).status_code == 502

        def _boom(appid, secret, code):
            raise httpx.ConnectError("unreachable")

        monkeypatch.setattr("app.routers.auth._exchange", _boom)
        assert client.post("/api/auth/login", json={"code": "x"}).status_code == 502
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_login_success_returns_openid_only(client, db_connection, monkeypatch):
    app.dependency_overrides[get_settings] = _settings_with_wechat
    try:
        monkeypatch.setattr(
            "app.routers.auth._exchange",
            lambda appid, secret, code: {"openid": "real-openid-1", "session_key": "sk-should-not-leak"},
        )
        resp = client.post("/api/auth/login", json={"code": "good"})
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"openid": "real-openid-1"}, "session_key 绝不外泄"
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_login_code_validation(client, db_connection):
    assert client.post("/api/auth/login", json={"code": ""}).status_code == 422
    assert client.post("/api/auth/login", json={}).status_code == 422


def test_login_502_on_malformed_upstream_payload(client, db_connection, monkeypatch):
    """对抗审查 F10：微信返回合法 JSON 但形状异常（数组/数字型 openid）→ 502，不裸抛 500。"""
    app.dependency_overrides[get_settings] = _settings_with_wechat
    try:
        monkeypatch.setattr("app.routers.auth._exchange", lambda appid, secret, code: ["not", "a", "dict"])
        assert client.post("/api/auth/login", json={"code": "x"}).status_code == 502

        monkeypatch.setattr("app.routers.auth._exchange", lambda appid, secret, code: {"openid": 12345})
        resp = client.post("/api/auth/login", json={"code": "x"})
        assert resp.status_code == 502, resp.text
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_mock_login_switch(client, db_connection):
    """mock_login_enabled=True（默认）放行 mock- openid；False 一律 401。"""
    resp = client.get("/api/orders/mine", headers={"X-Openid": "mock-switch-test"})
    assert resp.status_code == 200, "默认应放行 mock 登录"

    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://x:x@localhost/x", mock_login_enabled=False,
    )
    try:
        resp = client.get("/api/orders/mine", headers={"X-Openid": "mock-switch-test"})
        assert resp.status_code == 401
        # 真实 openid 形态（非 mock- 前缀）不受闸影响
        resp = client.get("/api/orders/mine", headers={"X-Openid": "real-openid-x"})
        assert resp.status_code == 200
    finally:
        app.dependency_overrides.pop(get_settings, None)
