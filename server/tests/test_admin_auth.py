"""0.22.0 管理端密码登录会话与 require_admin 双通道。"""
import pytest

from app.config import Settings
from app.database import engine
from app.main import app
from app.routers import admin_auth
from app.config import get_settings

TEST_DB_URL = str(engine.url)


@pytest.fixture(autouse=True)
def _clean_rate_limits():
    admin_auth._login_failures.clear()
    yield
    admin_auth._login_failures.clear()


def _override_settings(**kw):
    base = dict(
        database_url=TEST_DB_URL,
        admin_token="test-admin-token",
        session_secret="test-session-secret",
        admin_password="S3cret!pass",
        mock_login_enabled=True,
        session_ttl_seconds=604800,
    )
    base.update(kw)
    app.dependency_overrides[get_settings] = lambda: Settings(**base)


@pytest.fixture()
def restore_settings():
    prev = app.dependency_overrides.get(get_settings)
    yield
    if prev is None:
        app.dependency_overrides.pop(get_settings, None)
    else:
        app.dependency_overrides[get_settings] = prev


def test_password_login_issues_session_token_for_admin_header_and_bearer(client, restore_settings):
    _override_settings()
    bad = client.post("/api/admin/auth/login", json={"password": "wrong-pass"})
    assert bad.status_code == 401

    ok = client.post("/api/admin/auth/login", json={"password": "S3cret!pass"})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["token"].startswith("v1.") and body["expires_in"] > 0

    r1 = client.get("/api/admin/orders/board", headers={"X-Admin-Token": body["token"]})
    assert r1.status_code == 200, r1.text
    r2 = client.get("/api/admin/orders/board", headers={"Authorization": f"Bearer {body['token']}"})
    assert r2.status_code == 200
    # 会话 token 不能当用户 Bearer 用（sub != openid 数据存在性另说），登出接口可用
    out = client.post("/api/admin/auth/logout", headers={"X-Admin-Token": body["token"]})
    assert out.status_code == 200 and out.json()["ok"] is True


def test_require_admin_dual_channel_keeps_static_token_and_rejects_forgeries(client, restore_settings):
    _override_settings()
    assert client.get("/api/admin/orders/board", headers={"X-Admin-Token": "test-admin-token"}).status_code == 200
    assert client.get("/api/admin/orders/board", headers={"X-Admin-Token": "v1.fake.fake"}).status_code == 401
    # 普通用户 openid 的会话 token 不是 admin 角色，不能过管理端门禁
    from app.session_token import issue_token
    user_tok = issue_token("some-user-openid", "test-session-secret")
    assert client.get("/api/admin/orders/board", headers={"X-Admin-Token": user_tok}).status_code == 401
    admin_tok = issue_token("admin", "test-session-secret", ttl=3600)
    assert client.get("/api/admin/orders/board", headers={"X-Admin-Token": admin_tok}).status_code == 200


def test_admin_login_fallback_password_and_missing_session_secret(client, restore_settings):
    # 未单独配 admin_password 时回退校验 admin_token 原值，平滑过渡
    _override_settings(admin_password="")
    r = client.post("/api/admin/auth/login", json={"password": "test-admin-token"})
    assert r.status_code == 200

    # 无 session_secret 不签弱凭证 → 503
    _override_settings(session_secret="")
    r2 = client.post("/api/admin/auth/login", json={"password": "test-admin-token"})
    assert r2.status_code == 503


def test_admin_login_rate_limit_429_after_10_failures(client, restore_settings):
    _override_settings()
    for _ in range(10):
        assert client.post("/api/admin/auth/login", json={"password": "bad"}).status_code == 401
    assert client.post("/api/admin/auth/login", json={"password": "bad"}).status_code == 429
