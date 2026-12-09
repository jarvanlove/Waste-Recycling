"""问一问引擎配置端点（0.13.0）：GET/PUT /api/admin/llm/settings + GET /models。

- 独立端点而非扩展 /api/site：站点 PUT 全列覆写，两区块同端点会互踩；GET /api/site 公开
- key 只回布尔，绝不外泄；provider 语义 = 主用供应商（另一家自动为备），rule=纯规则
"""
import json

import pytest

from app.config import Settings, get_settings
from app.main import app
from app.models.entities import SiteSettings

ADMIN = {"X-Admin-Token": "test-admin-token"}


def _reset_site_row(db) -> None:
    """llm PUT 端点 db.commit() 按设计逃逸测试事务回滚（与 site.py 同先例），
    断言「默认迁移值」前须先把脏行归位，不依赖库内现状。"""
    row = db.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
        db.add(row)
    row.llm_provider = "minimax"
    row.llm_primary_model = ""
    row.llm_backup_model = ""
    row.llm_auto_refresh = False
    db.flush()


def _settings_with_keys() -> Settings:
    return Settings(
        database_url="postgresql://x:x@localhost/x",
        admin_token="test-admin-token",
        minimax_api_key="sk-minimax",
        minimax_base_url="https://api.minimax.test/v1",
        deepseek_api_key="sk-deepseek",
        deepseek_base_url="https://api.deepseek.test/v1",
    )


@pytest.fixture()
def client_keys(client):
    """覆盖 conftest 的 get_settings override：带上两家 LLM key（仍无微信凭据）。"""
    app.dependency_overrides[get_settings] = _settings_with_keys
    yield client
    app.dependency_overrides.pop(get_settings, None)


def test_llm_settings_get_defaults_and_requires_admin(client, db_connection):
    _reset_site_row(db_connection)
    assert client.get("/api/admin/llm/settings").status_code == 401
    body = client.get("/api/admin/llm/settings", headers=ADMIN).json()
    assert body["llm_provider"] == "minimax"
    assert body["llm_primary_model"] == ""
    assert body["llm_backup_model"] == ""
    assert type(body["llm_auto_refresh"]) is bool and body["llm_auto_refresh"] is False
    assert type(body["minimax_configured"]) is bool
    assert "sk-" not in json.dumps(body), "key 绝不外泄"


def test_llm_settings_put_roundtrip(client_keys, db_connection):
    resp = client_keys.put("/api/admin/llm/settings", headers=ADMIN, json={
        "llm_provider": "deepseek",
        "llm_primary_model": "deepseek-chat",
        "llm_backup_model": "MiniMax-M2",
        "llm_auto_refresh": True,
    })
    assert resp.status_code == 200, resp.text
    body = client_keys.get("/api/admin/llm/settings", headers=ADMIN).json()
    assert body["llm_provider"] == "deepseek"
    assert body["llm_primary_model"] == "deepseek-chat"
    assert body["llm_backup_model"] == "MiniMax-M2"
    assert body["llm_auto_refresh"] is True
    assert body["minimax_configured"] is True and body["deepseek_configured"] is True


def test_llm_settings_put_validation(client_keys, db_connection):
    base = {"llm_provider": "minimax", "llm_primary_model": "", "llm_backup_model": "", "llm_auto_refresh": False}
    assert client_keys.put("/api/admin/llm/settings", headers=ADMIN, json={**base, "llm_provider": "openai"}).status_code == 422
    assert client_keys.put("/api/admin/llm/settings", headers=ADMIN, json={**base, "llm_provider": "auto"}).status_code == 422
    assert client_keys.put("/api/admin/llm/settings", headers=ADMIN, json={**base, "llm_primary_model": "a\x00b"}).status_code == 422
    assert client_keys.put("/api/admin/llm/settings", headers=ADMIN, json={**base, "llm_primary_model": "m" * 65}).status_code == 422
    # 布尔字段拒绝无法识别的字符串（pydantic v2 会认 yes/no/on/off，Maybe 不行）
    assert client_keys.put("/api/admin/llm/settings", headers=ADMIN, json={**base, "llm_auto_refresh": "maybe"}).status_code == 422


def test_llm_settings_put_rejects_unconfigured_provider(client, db_connection):
    # conftest 默认 override 未配置 LLM key
    resp = client.put("/api/admin/llm/settings", headers=ADMIN, json={
        "llm_provider": "minimax", "llm_primary_model": "", "llm_backup_model": "", "llm_auto_refresh": False,
    })
    assert resp.status_code == 422, "未配置 key 的主供应商不得入库"
    # rule 模式无 key 要求，必须可保存
    resp = client.put("/api/admin/llm/settings", headers=ADMIN, json={
        "llm_provider": "rule", "llm_primary_model": "", "llm_backup_model": "", "llm_auto_refresh": False,
    })
    assert resp.status_code == 200, resp.text


def test_llm_models_requires_key_and_admin(client, db_connection):
    assert client.get("/api/admin/llm/models?provider=minimax").status_code == 401
    resp = client.get("/api/admin/llm/models?provider=minimax", headers=ADMIN)
    assert resp.status_code == 503, "未配置 key → 503"


def test_llm_models_success_normalizes(client_keys, db_connection, monkeypatch):
    import httpx

    payload = {
        "data": [
            {"id": "MiniMax-M2", "object": "model"},
            {"id": "text-embedding-01", "object": "model"},
            {"id": "abab6.5-chat", "object": "model"},
        ]
    }
    monkeypatch.setattr(
        "app.agent.providers.httpx.get",
        lambda url, headers=None, timeout=None: httpx.Response(
            200, json=payload, request=httpx.Request("GET", "https://api.test/models")
        ),
    )
    resp = client_keys.get("/api/admin/llm/models?provider=minimax", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    models = resp.json()["models"]
    assert "MiniMax-M2" in models and "abab6.5-chat" in models
    assert not any("embedding" in m for m in models), "非 chat 模型必须过滤"


def test_llm_models_upstream_error_502(client_keys, db_connection, monkeypatch):
    import httpx

    monkeypatch.setattr(
        "app.agent.providers.httpx.get",
        lambda url, headers=None, timeout=None: httpx.Response(
            500, json={"error": "x"}, request=httpx.Request("GET", "https://api.test/models")
        ),
    )
    resp = client_keys.get("/api/admin/llm/models?provider=deepseek", headers=ADMIN)
    assert resp.status_code == 502, resp.text


def test_llm_models_malformed_payload_502(client_keys, db_connection, monkeypatch):
    """对抗审查 F10：data 为 null / 数字型 id → 502，不裸抛 500，且不把坏结果写进缓存。"""
    import httpx

    from app.agent.providers import _CHAT_MODEL_CACHE

    _CHAT_MODEL_CACHE.clear()
    monkeypatch.setattr(
        "app.agent.providers.httpx.get",
        lambda url, headers=None, timeout=None: httpx.Response(
            200, json={"data": None}, request=httpx.Request("GET", "https://api.test/models")
        ),
    )
    resp = client_keys.get("/api/admin/llm/models?provider=minimax", headers=ADMIN)
    assert resp.status_code == 502, resp.text
    assert "minimax" not in _CHAT_MODEL_CACHE, "坏目录绝不缓存（否则 24h 内持续返回旧/坏结果）"


def test_llm_models_refresh_bypasses_cache(client_keys, db_connection, monkeypatch):
    """对抗审查 F7：手动刷新（refresh=1）必须旁路 24h TTL，拿不到变更的缓存会让设置页持续显示旧目录。"""
    import httpx

    from app.agent.providers import _CHAT_MODEL_CACHE

    _CHAT_MODEL_CACHE.clear()
    payloads = iter([
        {"data": [{"id": "MiniMax-M2"}]},
        {"data": [{"id": "MiniMax-M4"}]},
    ])
    calls = {"n": 0}

    def _fake_get(url, headers=None, timeout=None):
        calls["n"] += 1
        return httpx.Response(200, json=next(payloads), request=httpx.Request("GET", "https://api.test/models"))

    monkeypatch.setattr("app.agent.providers.httpx.get", _fake_get)
    first = client_keys.get("/api/admin/llm/models?provider=minimax", headers=ADMIN).json()["models"]
    assert first == ["MiniMax-M2"]
    # 不带 refresh：命中缓存，不再外呼
    again = client_keys.get("/api/admin/llm/models?provider=minimax", headers=ADMIN).json()["models"]
    assert again == ["MiniMax-M2"] and calls["n"] == 1
    # 带 refresh=1：旁路缓存重新外呼，拿到变更后的目录
    refreshed = client_keys.get("/api/admin/llm/models?provider=minimax&refresh=1", headers=ADMIN).json()["models"]
    assert refreshed == ["MiniMax-M4"] and calls["n"] == 2
    _CHAT_MODEL_CACHE.clear()
