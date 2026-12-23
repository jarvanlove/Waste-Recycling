"""真实微信登录（0.13.0）+ 会话凭证（0.14.0，V2 加固）：POST /api/auth/login 为纯凭证交换 + mock 闸。

- 未配置 WECHAT_APPID/WECHAT_SECRET → 503
- 微信 errcode 40029/40163/45011 → 422（凭证类，客户端可重试）；其余 errcode/网络错 → 502
- 成功回 {openid, token, expires_in}：session_key 不落库不进响应；端点零写库副作用（建档在 get_current_user 首访）
- 0.14.0：token 为 HMAC 签名会话凭证；受保护端点只认 Authorization: Bearer；
  mock- token 免验签直通但受 settings.mock_login_enabled 闸控（生产 .env 置 false）
"""
from app.config import Settings, get_settings
from app.main import app


def _settings_with_wechat() -> Settings:
    return Settings(
        database_url="postgresql://x:x@localhost/x",
        wechat_appid="wx-test",
        wechat_secret="secret-test",
        session_secret="test-session-secret",  # 0.14.0：签发 token 的前提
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
        assert "invalid code" not in resp.json()["detail"]  # 0.22.0 不透传上游 errmsg
        assert "重试" in resp.json()["detail"]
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


def test_login_success_returns_openid_and_token(client, db_connection, monkeypatch):
    app.dependency_overrides[get_settings] = _settings_with_wechat
    try:
        monkeypatch.setattr(
            "app.routers.auth._exchange",
            lambda appid, secret, code: {"openid": "real-openid-1", "session_key": "sk-should-not-leak"},
        )
        resp = client.post("/api/auth/login", json={"code": "good"})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert set(body) == {"openid", "token", "expires_in"}, "登录回执三字段"
        assert body["openid"] == "real-openid-1"
        assert "session_key" not in resp.text, "session_key 绝不外泄"
        # token 必须能被服务端密钥验签回同一 openid
        from app.session_token import verify_token
        from tests.conftest import TEST_SESSION_SECRET

        assert verify_token(body["token"], TEST_SESSION_SECRET) == "real-openid-1"
        assert body["expires_in"] == 604800
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_login_503_when_session_secret_unconfigured(client, db_connection, monkeypatch):
    """0.14.0：SESSION_SECRET 未配置 → 登录 503（不签发弱凭证），受保护端点同样 503。

    0.14.0 修复轮：签名守卫前置在 _exchange 之前——code 一次性，不得先烧 code 再 503，
    故这里 _exchange 若被调用直接断言失败。"""
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://x:x@localhost/x",
        wechat_appid="wx-test", wechat_secret="secret-test", session_secret="",
    )

    def _must_not_exchange(appid, secret, code):
        raise AssertionError("签名配置缺失时不得调用微信 _exchange（code 会被烧掉）")

    try:
        monkeypatch.setattr("app.routers.auth._exchange", _must_not_exchange)
        resp = client.post("/api/auth/login", json={"code": "good"})
        assert resp.status_code == 503, resp.text
        assert "SESSION_SECRET" in resp.json()["detail"]

        from app.session_token import issue_token

        token = issue_token("real-openid-1", "any-secret")
        resp = client.get("/api/orders/mine", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 503, "Bearer 通道同样 503，不静默降级"
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_login_503_on_blank_secret_zero_ttl(client, db_connection, monkeypatch):
    """0.14.0 修复轮：空白（whitespace-only）SESSION_SECRET 与非正 TTL 同属配置事故。

    两者都必须 503 且不得触碰 _exchange；否则登录回 200+expires_in=0 的废凭证，
    或空白密钥签出形同虚设的签名。"""
    def _must_not_exchange(appid, secret, code):
        raise AssertionError("配置事故必须在 _exchange 之前拦截")

    monkeypatch.setattr("app.routers.auth._exchange", _must_not_exchange)
    cases = [
        Settings(
            database_url="postgresql://x:x@localhost/x",
            wechat_appid="wx-test", wechat_secret="secret-test",
            session_secret="   ",  # 只含空白：Presence check 之外必须 strip
        ),
        Settings(
            database_url="postgresql://x:x@localhost/x",
            wechat_appid="wx-test", wechat_secret="secret-test",
            session_secret="test-session-secret", session_ttl_seconds=0,  # 非正 TTL
        ),
    ]
    for bad in cases:
        app.dependency_overrides[get_settings] = lambda: bad
        try:
            resp = client.post("/api/auth/login", json={"code": "good"})
            assert resp.status_code == 503, resp.text
        finally:
            app.dependency_overrides.pop(get_settings, None)


def test_bearer_scheme_case_insensitive(client, db_connection):
    """0.14.0 修复轮：HTTP 认证方案名大小写不敏感（RFC 9110），bearer/Bearer 等价。"""
    from app.session_token import issue_token

    good = issue_token("case-user-1", "test-session-secret")
    resp = client.get("/api/orders/mine", headers={"Authorization": f"bearer {good}"})
    assert resp.status_code == 200, resp.text


def test_bearer_flow_end_to_end(client, db_connection):
    """0.14.0 核心链路：合法 Bearer 访问受保护端点 200 + 首访建档；伪造/过期 401。"""
    from app.session_token import issue_token

    good = issue_token("bearer-user-1", "test-session-secret")
    resp = client.get("/api/orders/mine", headers={"Authorization": f"Bearer {good}"})
    assert resp.status_code == 200, resp.text
    from app.models.entities import User
    from sqlalchemy import select

    assert db_connection.scalar(select(User).where(User.openid == "bearer-user-1")) is not None, "首访建档"

    forged = good[:-2] + ("aa" if not good.endswith("aa") else "bb")
    assert client.get("/api/orders/mine", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    expired = issue_token("bearer-user-1", "test-session-secret", now=1, ttl=10)
    resp = client.get("/api/orders/mine", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401
    assert "过期" in resp.json()["detail"] or "无效" in resp.json()["detail"]


def test_bearer_requires_prefix_and_mock_gate(client, db_connection):
    """凭证形态闸门：非 Bearer 前缀 401；mock- token 闸开直通、闸关 401。"""
    assert client.get("/api/orders/mine", headers={"Authorization": "mock-gate-user"}).status_code == 401
    resp = client.get("/api/orders/mine", headers={"Authorization": "Bearer mock-gate-user"})
    assert resp.status_code == 200, "mock 闸开（默认）时 mock- token 直通"

    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://x:x@localhost/x", mock_login_enabled=False,
        session_secret="test-session-secret",
    )
    try:
        resp = client.get("/api/orders/mine", headers={"Authorization": "Bearer mock-gate-user"})
        assert resp.status_code == 401, "闸关时 mock- token 一律 401（生产形态）"
        # 闸关不影响合法 Bearer（服务端密钥背书，与闸无关）
        from app.session_token import issue_token

        good = issue_token("real-user-x", "test-session-secret")
        assert client.get("/api/orders/mine", headers={"Authorization": f"Bearer {good}"}).status_code == 200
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
    """mock_login_enabled=True（默认）放行 mock- token；False 时 mock- 一律 401。

    0.14.0：裸 openid 直传头已移除（V2 加固），不存在「真实 openid 免凭证」通道。"""
    resp = client.get("/api/orders/mine", headers={"Authorization": "Bearer mock-switch-test"})
    assert resp.status_code == 200, "默认应放行 mock 登录"

    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://x:x@localhost/x", mock_login_enabled=False,
        session_secret="test-session-secret",
    )
    try:
        resp = client.get("/api/orders/mine", headers={"Authorization": "Bearer mock-switch-test"})
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.pop(get_settings, None)
