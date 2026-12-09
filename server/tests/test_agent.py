import json
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.agent import engine
from app.agent.client import ChatClient
from app.agent.tools import TOOL_SPECS
from app.config import Settings
from app.models.entities import Category, PriceChangeLog, PriceItem, PriceList, SiteSettings

USER = {"Authorization": "Bearer mock-test-openid-agent"}


def _clear(db: Session) -> None:
    # 不删 Category/Order 等：开发库订单引用品类，FK 会炸（沿用 test_ledger._clear 先例）
    db.execute(delete(PriceChangeLog))
    db.execute(delete(PriceItem))
    db.execute(delete(PriceList))
    db.flush()


def _seed_today(db: Session, rows: list[tuple[str, str, str, str]]) -> None:
    """rows: (parent_name, category_name, pricing_type, unit_price)"""
    price_list = PriceList(effective_date=date.today().isoformat())
    db.add(price_list)
    db.flush()
    parents: dict[str, Category] = {}
    for parent_name, name, pricing_type, price in rows:
        if parent_name not in parents:
            parents[parent_name] = Category(name=parent_name, pricing_type=pricing_type)
            db.add(parents[parent_name])
            db.flush()
        cat = Category(name=name, parent_id=parents[parent_name].id, pricing_type=pricing_type)
        db.add(cat)
        db.flush()
        db.add(PriceItem(price_list_id=price_list.id, category_id=cat.id,
                         unit_price=Decimal(price), unit="台" if pricing_type == "unit" else "kg"))
        db.flush()


_DEFAULT_ROWS = [
    ("纸类", "黄板纸（纸皮）", "weight", "1.20"),
    ("金属", "废铁", "weight", "1.50"),
    ("家电", "旧空调", "unit", "150.00"),
]


def test_tool_specs_shape():
    assert len(TOOL_SPECS) == 2
    names = set()
    for spec in TOOL_SPECS:
        assert spec["type"] == "function"
        names.add(spec["function"]["name"])
        assert spec["function"]["parameters"]["type"] == "object"
    assert names == {"get_today_prices", "get_order"}


def test_client_init():
    client = ChatClient(base_url="https://x", api_key="k", model="m")
    assert client.base_url == "https://x"
    assert client.api_key == "k"
    assert client.model == "m"


def test_chat_matches_alias_and_prices(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    resp = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "黄板纸（纸皮）" in body["reply"]
    assert "¥1.20/kg" in body["reply"]
    assert "以实际称重日价为准" in body["reply"]
    assert body["card"] is None, "称重品类不出卡片"


def test_chat_multi_hit_joins_lines(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮和旧空调多少钱"}).json()
    assert "黄板纸（纸皮）" in body["reply"]
    assert "旧空调" in body["reply"]
    assert "\n" in body["reply"]


def test_chat_unit_item_returns_card(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    card = body["card"]
    assert card is not None
    assert card["category_name"] == "旧空调"
    assert card["quantity"] == 1
    assert "150.00" in card["price_text"]


def test_chat_parses_chinese_qty(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调两台多少钱"}).json()
    assert body["card"]["quantity"] == 2
    assert "300.00" in body["card"]["price_text"]


def test_chat_no_hit_fallback_lists_parents(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "你们收不收旧轮胎"}).json()
    assert "拿不准" in body["reply"]
    for parent in ["纸类", "金属", "家电"]:
        assert parent in body["reply"]
    assert body["card"] is None


def test_chat_no_pricelist_today(client, db_connection):
    _clear(db_connection)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"}).json()
    assert "价目还没更新" in body["reply"]
    assert body["card"] is None


def test_chat_requires_auth_and_length(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    assert client.post("/api/agent/chat", json={"message": "纸皮"}).status_code == 401
    assert client.post("/api/agent/chat", headers=USER, json={"message": "字" * 201}).status_code == 422


# ---------- LLM 路径（0.10.0）：Fake 注入，零触网 ----------


class _FakeToolCall:
    def __init__(self, call_id: str, name: str, arguments: str):
        self.id = call_id
        self.function = type("F", (), {"name": name, "arguments": arguments})()


class _FakeResp:
    def __init__(self, content=None, tool_calls=None):
        message = type("M", (), {"content": content, "tool_calls": tool_calls})()
        self.choices = [type("C", (), {"message": message})()]


class _FakeCompletions:
    """按 script 顺序吐响应，记录每次 create 的入参。"""

    def __init__(self, script: list):
        self.script = list(script)
        self.calls: list[dict] = []

    def create(self, model, messages, tools=None, tool_choice=None, max_tokens=None, temperature=None):
        self.calls.append({"model": model, "messages": [dict(m) for m in messages], "tools": tools})
        return self.script.pop(0)


def _client_with(script: list) -> tuple[ChatClient, _FakeCompletions]:
    comps = _FakeCompletions(script)
    fake_openai = type("O", (), {"chat": type("Ch", (), {"completions": comps})()})()
    return ChatClient(base_url="https://x", api_key="k", model="m", client=fake_openai), comps


def test_client_returns_direct_text():
    c, comps = _client_with([_FakeResp(content=" 你好 ")])
    assert c.chat([{"role": "user", "content": "hi"}]) == "你好"
    assert comps.calls[0]["model"] == "m"


def test_client_tool_loop_executes_and_continues():
    calls = [_FakeToolCall("call_1", "get_today_prices", '{"category_name": "纸皮"}')]
    c, comps = _client_with([
        _FakeResp(content=None, tool_calls=calls),
        _FakeResp(content="纸皮今日 ¥1.20/kg"),
    ])
    seen: list[tuple[str, dict]] = []

    def execute(name, args):
        seen.append((name, args))
        return json.dumps([{"category_name": "黄板纸（纸皮）"}], ensure_ascii=False)

    out = c.chat([{"role": "user", "content": "纸皮多少钱"}], tools=[{"type": "function"}], execute=execute)
    assert out == "纸皮今日 ¥1.20/kg"
    assert seen == [("get_today_prices", {"category_name": "纸皮"})]
    second = comps.calls[1]["messages"]
    assert any(m.get("role") == "tool" and "黄板纸" in m.get("content", "") for m in second)
    assert second[-1]["tool_call_id"] == "call_1"


def test_client_max_rounds_returns_last_round_text():
    script = [
        _FakeResp(content=f"第{i}轮", tool_calls=[_FakeToolCall(f"c{i}", "get_today_prices", "{}")])
        for i in range(3)
    ]
    c, comps = _client_with(script)
    out = c.chat(
        [{"role": "user", "content": "hi"}],
        tools=[{"type": "function"}],
        execute=lambda name, args: "[]",
        max_rounds=2,
    )
    assert out == "第1轮"
    assert len(comps.calls) == 2


def test_client_empty_response_raises():
    c, _ = _client_with([_FakeResp(content=None)])
    with pytest.raises(ValueError):
        c.chat([{"role": "user", "content": "hi"}])


class FakeChatClient:
    """answer_with_llm 用的假 client：记录 tools，可选跑一遍 execute，可选抛错。"""

    def __init__(self, reply: str = "旧空调今日 ¥150.00/台，按件一口价。以实际称重日价为准。", error: Exception | None = None):
        self.reply = reply
        self.error = error
        self.calls: list[dict] = []

    def chat(self, messages, tools=None, execute=None, max_rounds=4):
        self.calls.append({"messages": messages, "tools": tools})
        if self.error:
            raise self.error
        if execute:
            execute("get_today_prices", {"category_name": "旧空调"})
        return self.reply


def _patch_llm_settings(monkeypatch, api_key: str = "sk-test", base_url: str = "https://api.test"):
    """0.13.0：chat() 改走 Depends(get_settings)，经 dependency_overrides 注入；key 用 MiniMax 槽位。"""
    from app.config import get_settings
    from app.main import app

    settings = Settings(
        database_url="postgresql://x:x@localhost/x",
        minimax_api_key=api_key,
        minimax_base_url=base_url,
        deepseek_api_key="",  # 显式清空：未传字段会回退读根 .env 的真 key
        deepseek_base_url="",
        mock_login_enabled=True,  # 钉值防根 .env 本地关闸漏进 hermetic 测试（0.16.0 踩坑修复）
    )
    app.dependency_overrides[get_settings] = lambda: settings


def _set_site(db: Session, provider: str = "minimax") -> None:
    """llm PUT 端点 db.commit() 按设计逃逸测试事务回滚（与 site.py 同先例），
    可能留下脏行；LLM 路径测试须显式落位 site 行，不依赖库内现状。"""
    row = db.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
        db.add(row)
        db.flush()
    row.llm_provider = provider
    db.flush()


def test_llm_path_uses_client_and_attaches_card(client, db_connection, monkeypatch):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    _set_site(db_connection)
    fake = FakeChatClient()
    _patch_llm_settings(monkeypatch)
    monkeypatch.setattr("app.routers.agent.ChatClient", lambda **kwargs: fake)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "旧空调多少钱"}).json()
    assert body["reply"] == fake.reply
    assert len(fake.calls) == 1
    assert [t["function"]["name"] for t in fake.calls[0]["tools"]] == ["get_today_prices"]
    card = body["card"]
    assert card is not None
    assert card["category_name"] == "旧空调"
    assert card["quantity"] == 1


def test_llm_error_falls_back_to_rule(client, db_connection, monkeypatch):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    _set_site(db_connection)
    _patch_llm_settings(monkeypatch)
    monkeypatch.setattr("app.routers.agent.ChatClient", lambda **kwargs: FakeChatClient(error=RuntimeError("boom")))
    resp = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "黄板纸（纸皮）" in body["reply"]
    assert "以实际称重日价为准" in body["reply"]
    assert body["card"] is None


def test_no_key_uses_rule_engine(client, db_connection, monkeypatch):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    _set_site(db_connection)
    _patch_llm_settings(monkeypatch, api_key="", base_url="")

    def _must_not_construct(**kwargs):
        raise AssertionError("未配置 OPENAI_* 不应构造 LLM client")

    monkeypatch.setattr("app.routers.agent.ChatClient", _must_not_construct)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱"}).json()
    assert "黄板纸（纸皮）" in body["reply"]


def test_llm_tool_execute_matches_bidirectionally():
    items = [
        {
            "category_id": 1,
            "category_name": "黄板纸（纸皮）",
            "parent_name": "纸类",
            "unit_price": "1.20",
            "unit": "kg",
            "pricing_type": "weight",
        },
        {
            "category_id": 2,
            "category_name": "废铁",
            "parent_name": "金属",
            "unit_price": "1.50",
            "unit": "kg",
            "pricing_type": "weight",
        },
    ]

    class Recorder:
        def chat(self, messages, tools=None, execute=None, max_rounds=4):
            # 反向：查询词「铁」⊂ 品类名「废铁」
            rows = json.loads(execute("get_today_prices", {"category_name": "铁"}))
            assert [r["category_name"] for r in rows] == ["废铁"]
            # 正向：别名「纸皮」⊂ 查询词
            rows = json.loads(execute("get_today_prices", {"category_name": "纸皮"}))
            assert [r["category_name"] for r in rows] == ["黄板纸（纸皮）"]
            assert json.loads(execute("get_today_prices", {"category_name": "不存在的"})) == []
            assert json.loads(execute("get_today_prices", {"category_name": " "})) == []
            return "ok"

    result = engine.answer_with_llm("纸皮多少钱", items, Recorder())
    assert result == {"reply": "ok", "card": None}


def test_chat_client_preserves_reasoning_content_in_tool_followup():
    """对抗审查 F3：tool 续轮必须回传 reasoning_content（MiniMax-M4 要求；DeepSeek 思考模式缺省 400）。"""
    from types import SimpleNamespace

    calls: list[dict] = []

    class _Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                msg = SimpleNamespace(
                    content="",
                    reasoning_content="思考：先查今日价目",
                    tool_calls=[SimpleNamespace(
                        id="call_1",
                        function=SimpleNamespace(name="get_today_prices", arguments="{}"),
                    )],
                )
            else:
                msg = SimpleNamespace(content="最终答复", reasoning_content=None, tool_calls=[])
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    fake = SimpleNamespace(chat=SimpleNamespace(completions=_Completions()))
    client = ChatClient(base_url="https://api.test/v1", api_key="sk-test", model="m", client=fake)
    out = client.chat(
        [{"role": "user", "content": "纸皮多少钱"}],
        tools=[{"type": "function", "function": {"name": "get_today_prices"}}],
        execute=lambda name, args: "[]",
    )
    assert out == "最终答复"
    assistant_msg = calls[1]["messages"][1]  # tool_calls 后的 assistant 消息
    assert assistant_msg["reasoning_content"] == "思考：先查今日价目"
