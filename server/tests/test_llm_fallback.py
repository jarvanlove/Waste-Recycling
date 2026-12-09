"""LLM 主备降级链（0.13.0）：主用供应商 → 另一家自动为备 → 规则引擎。

- provider=minimax（默认）：MiniMax 主 → DeepSeek 备；provider=deepseek 反序；rule=纯规则
- 模型名留空 + llm_auto_refresh=true → 官方 /v1/models 取列表首位（缓存 24h），取不到静态兜底
- 模型名非空 → 用户指定优先，不发起取模型请求
- 未配置 key 的供应商直接跳过（不构造 client）
"""
from app.agent.providers import DEFAULT_MODEL
from app.config import Settings
from app.models.entities import SiteSettings

USER = {"Authorization": "Bearer mock-llm-fallback-user"}


def _settings_full() -> Settings:
    return Settings(
        database_url="postgresql://x:x@localhost/x",
        minimax_api_key="sk-minimax",
        minimax_base_url="https://api.minimax.test/v1",
        deepseek_api_key="sk-deepseek",
        deepseek_base_url="https://api.deepseek.test/v1",
        mock_login_enabled=True,  # mock- 直通闸显式钉值：未传字段会回退读根 .env，本地关闸会 401（0.16.0 踩坑修复）
    )


def _set_site(db, provider="minimax", primary="", backup="", auto_refresh=False):
    row = db.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
        db.add(row)
        db.flush()
    row.llm_provider = provider
    row.llm_primary_model = primary
    row.llm_backup_model = backup
    row.llm_auto_refresh = auto_refresh
    db.flush()


class _ScriptedClient:
    """按构造顺序消费 script：每项是回复文本或异常。"""

    def __init__(self, script, constructed: list[dict]):
        self.script = script
        self.constructed = constructed

    def __call__(self, **kwargs):
        self.constructed.append(kwargs)
        return self

    def chat(self, messages, tools=None, execute=None, max_rounds=4):
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _seed_prices(client, db):
    from tests.test_agent import _clear, _seed_today, _DEFAULT_ROWS

    _clear(db)
    _seed_today(db, _DEFAULT_ROWS)


def _patch_agent_settings(monkeypatch, settings: Settings):
    """chat() 走 Depends(get_settings)：经 dependency_overrides 注入（0.13.0 缝）。"""
    from app.config import get_settings
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: settings


def test_chain_minimax_first_then_deepseek(client, db_connection, monkeypatch, caplog):
    import logging

    _seed_prices(client, db_connection)
    _set_site(db_connection)  # 默认 provider=minimax
    _patch_agent_settings(monkeypatch, _settings_full())
    script = [RuntimeError("minimax down"), "DeepSeek 答复"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))

    with caplog.at_level(logging.WARNING):
        body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    assert body["reply"] == "DeepSeek 答复"
    assert [c["api_key"] for c in constructed] == ["sk-minimax", "sk-deepseek"], "主备顺序必须 MiniMax→DeepSeek"
    assert any("minimax" in r.message and "failed" in r.message for r in caplog.records)


def test_chain_both_fail_falls_to_rule(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection)
    _patch_agent_settings(monkeypatch, _settings_full())
    script = [RuntimeError("minimax down"), RuntimeError("deepseek down")]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"}).json()
    assert "黄板纸" in body["reply"], "主备全败必须落规则引擎"
    assert len(constructed) == 2


def test_provider_rule_never_constructs_client(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection, provider="rule")
    _patch_agent_settings(monkeypatch, _settings_full())

    def _must_not_construct(**kwargs):
        raise AssertionError("rule 模式不应构造 LLM client")

    monkeypatch.setattr("app.routers.agent.ChatClient", _must_not_construct)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"}).json()
    assert "黄板纸" in body["reply"]


def test_deepseek_primary_reverses_chain(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection, provider="deepseek")
    _patch_agent_settings(monkeypatch, _settings_full())
    # 工厂惰性化（F6）：主用成功即返，备方不构造——要验证链序须让主用先失败
    script = [RuntimeError("deepseek down"), "MiniMax 答复"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    assert body["reply"] == "MiniMax 答复"
    assert [c["api_key"] for c in constructed] == ["sk-deepseek", "sk-minimax"], "DeepSeek 主用时链序为 DeepSeek→MiniMax"


def test_backup_not_constructed_when_primary_succeeds(client, db_connection, monkeypatch):
    """对抗审查 F6 钉死：主用成功 → 备方工厂完全不触发（不解析模型、不打 /models、不构造 client）。"""
    _seed_prices(client, db_connection)
    _set_site(db_connection, provider="minimax", backup="deepseek-flash")
    _patch_agent_settings(monkeypatch, _settings_full())

    def _must_not_fetch(provider, settings):
        raise AssertionError("主用成功时不应解析备方模型")

    monkeypatch.setattr("app.agent.providers.fetch_chat_models", _must_not_fetch)
    script = ["MiniMax 答复"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    assert body["reply"] == "MiniMax 答复"
    assert [c["api_key"] for c in constructed] == ["sk-minimax"]


def test_configured_model_wins_no_fetch(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection, provider="deepseek", primary="deepseek-reasoner")
    _patch_agent_settings(monkeypatch, _settings_full())

    def _must_not_fetch(provider, settings):
        raise AssertionError("模型名已指定时不应请求官方接口")

    monkeypatch.setattr("app.agent.providers.fetch_chat_models", _must_not_fetch)
    script = ["ok"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"})
    assert constructed[0]["model"] == "deepseek-reasoner"


def test_empty_model_with_refresh_fetches_latest(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection, auto_refresh=True)
    _patch_agent_settings(monkeypatch, _settings_full())
    monkeypatch.setattr(
        "app.agent.providers.fetch_chat_models",
        lambda provider, settings: ["MiniMax-M2", "abab6.5-chat"],
    )
    script = ["ok"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"})
    assert constructed[0]["model"] == "MiniMax-M2", "留空+自动刷新应取官方列表首位为最新"


def test_empty_model_no_refresh_uses_static_default(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection, auto_refresh=False)
    _patch_agent_settings(monkeypatch, _settings_full())

    def _must_not_fetch(provider, settings):
        raise AssertionError("auto_refresh=false 且未指定模型时不应请求官方接口")

    monkeypatch.setattr("app.agent.providers.fetch_chat_models", _must_not_fetch)
    script = ["ok"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"})
    assert constructed[0]["model"] == DEFAULT_MODEL["minimax"]


def test_empty_model_fetch_failure_uses_static_default(client, db_connection, monkeypatch):
    import httpx

    _seed_prices(client, db_connection)
    _set_site(db_connection, auto_refresh=True)
    _patch_agent_settings(monkeypatch, _settings_full())

    def _boom(provider, settings):
        raise httpx.ConnectError("models unreachable")

    monkeypatch.setattr("app.agent.providers.fetch_chat_models", _boom)
    script = ["ok"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"})
    assert constructed[0]["model"] == DEFAULT_MODEL["minimax"]


def test_missing_key_provider_skipped(client, db_connection, monkeypatch):
    _seed_prices(client, db_connection)
    _set_site(db_connection)
    settings = Settings(
        database_url="postgresql://x:x@localhost/x",
        minimax_api_key="",  # 未配置主供应商
        deepseek_api_key="sk-deepseek",
        deepseek_base_url="https://api.deepseek.test/v1",
        mock_login_enabled=True,  # 同上：钉值防根 .env 本地覆盖漏进 hermetic 测试
    )
    _patch_agent_settings(monkeypatch, settings)
    script = ["DeepSeek 答复"]
    constructed: list[dict] = []
    monkeypatch.setattr("app.routers.agent.ChatClient", _ScriptedClient(script, constructed))
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    assert body["reply"] == "DeepSeek 答复"
    assert [c["api_key"] for c in constructed] == ["sk-deepseek"]
