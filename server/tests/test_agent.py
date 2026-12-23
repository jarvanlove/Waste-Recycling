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
    order_spec = next(s for s in TOOL_SPECS if s["function"]["name"] == "get_order")["function"]
    assert "required" not in order_spec["parameters"], "全参数可选，省略 required 兼容严格校验供应商"
    assert order_spec["parameters"]["properties"]["status"]["enum"] == ["pending", "accepted", "done", "cancelled"]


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
    def __init__(self, content=None, tool_calls=None, finish_reason=None):
        message = type("M", (), {"content": content, "tool_calls": tool_calls})()
        self.choices = [type("C", (), {"message": message, "finish_reason": finish_reason})()]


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


def test_client_rejects_length_truncation():
    c, _ = _client_with([_FakeResp(content="你的单实际结算 ¥1", finish_reason="length")])
    with pytest.raises(ValueError, match="截断"):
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
    assert [t["function"]["name"] for t in fake.calls[0]["tools"]] == ["get_today_prices", "get_order"]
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


# ---------- 0.17.0：域外话术确定性拦截 + get_order 查单 ----------


@pytest.mark.parametrize("question", ["今日金价多少", "黄金价格", "今天股票行情", "今天天气好吗", "比特币多少钱"])
def test_out_of_domain_redirects_warmly(client, db_connection, question):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    _set_site(db_connection, provider="rule")
    body = client.post("/api/agent/chat", headers=USER, json={"message": question}).json()
    assert "只熟悉本站的回收价" in body["reply"]
    assert "上门收" in body["reply"]
    assert "拿不准" not in body["reply"]
    assert body["card"] is None


def test_out_of_domain_without_pricelist(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    body = client.post("/api/agent/chat", headers=USER, json={"message": "今日金价"}).json()
    assert "只熟悉本站的回收价" in body["reply"]
    assert "价目还没更新" not in body["reply"]
    assert body["out_of_domain"] is True


def test_out_of_domain_does_not_hijack_price_mix(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    _set_site(db_connection, provider="rule")
    body = client.post("/api/agent/chat", headers=USER, json={"message": "纸皮多少钱，顺便今天天气怎么样"}).json()
    assert "黄板纸（纸皮）" in body["reply"]
    assert body["out_of_domain"] is False


def test_out_of_domain_short_circuits_llm(client, db_connection, monkeypatch):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS)
    _set_site(db_connection)
    _patch_llm_settings(monkeypatch)
    fake = FakeChatClient()
    monkeypatch.setattr("app.routers.agent.ChatClient", lambda **kwargs: fake)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "今日金价多少"}).json()
    assert "只熟悉本站的回收价" in body["reply"]
    assert len(fake.calls) == 0, "纯域外问题应在调 LLM 前确定性短路"


@pytest.mark.parametrize(
    "msg,hit",
    [
        ("我的单到哪了", True),
        ("上次结算多少钱", True),
        ("单号 R20261209-4820 好了吗", True),
        ("单号R20261209-4820好了吗", True),
        ("尾号 4820 好了吗", True),
        ("r20261209-4820", True),
        ("师傅接单了吗", True),
        ("纸皮多少钱", False),
        ("旧空调两台多少钱", False),
        ("预约上门多少钱", False),
        ("下单怎么收费", False),
        ("今日金价", False),
    ],
)
def test_order_intent_matching(msg, hit):
    assert engine._order_intent(msg)[0] is hit


def _seed_done_order(client, db: Session, weight: str = "2.00", unit_price: str = "1.50") -> tuple[str, str]:
    """真实 API 建单 → 接单 → 现金结算；返回 (order_no, 实付金额字符串)。"""
    _seed_today(db, _DEFAULT_ROWS)
    ADMIN = {"X-Admin-Token": "test-admin-token"}
    created = client.post(
        "/api/orders", headers=USER,
        json={"type": "dropoff", "items": [{"category_id": _iron_id(db), "weight": weight}]},
    ).json()
    oid, order_no = created["id"], created["order_no"]
    client.post(f"/api/admin/orders/{oid}/accept", headers=ADMIN)
    amount = str((Decimal(weight) * Decimal(unit_price)).quantize(Decimal("0.01")))
    resp = client.post(
        "/api/settlements", headers=ADMIN,
        json={
            "order_id": oid, "method": "cash",
            "items": [{"category_id": _iron_id(db), "weight": weight}],
        },
    )
    assert resp.status_code == 200, resp.text
    return order_no, amount


def _iron_id(db: Session) -> int:
    cat = db.query(Category).filter_by(name="废铁").order_by(Category.id.desc()).first()
    return cat.id


def test_rule_mode_order_queries(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    order_no, amount = _seed_done_order(client, db_connection)

    body = client.post("/api/agent/chat", headers=USER, json={"message": "我的单到哪了"}).json()
    assert order_no in body["reply"] and "已完成" in body["reply"] and amount in body["reply"]
    assert body["card"] is None

    # 再下一笔新待接单：问「上次结算」应跳过最新待接单，报最近已结算单
    _seed_today_extra_pending(client, db_connection)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "上次结算多少钱"}).json()
    assert order_no in body["reply"] and f"实际结算 ¥{amount}（现金）" in body["reply"]

    body = client.post("/api/agent/chat", headers=USER, json={"message": f"单号 {order_no.lower()} 好了吗"}).json()
    assert order_no in body["reply"] and "已完成" in body["reply"]

    # 整数重量去尾零不误删有效位（Decimal('20') 直接 rstrip('0') 会变成 2）
    no3 = _seed_today_extra_pending(client, db_connection, weight="20.00")
    body = client.post("/api/agent/chat", headers=USER, json={"message": f"单号 {no3} 好了吗"}).json()
    assert "废铁20kg" in body["reply"] and "废铁2kg" not in body["reply"]


def _seed_today_extra_pending(client, db: Session, weight: str = "1.00", time_slot: str | None = None) -> str:
    # 含自由文本时段的历史单直接落库，验证 Agent 对旧数据 time_slot 的脱敏过滤
    payload = {"type": "dropoff", "items": [{"category_id": _iron_id(db), "weight": weight}]}
    if time_slot:
        payload["address"] = "幸福路1号"
    body = client.post("/api/orders", headers=USER, json=payload).json()
    if time_slot:
        from app.models.entities import Order
        row = db.query(Order).filter_by(order_no=body["order_no"]).one()
        row.time_slot = time_slot
        db.flush()
    return body["order_no"]


def test_order_query_scoped_to_user(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    order_no, amount = _seed_done_order(client, db_connection)
    other = {"Authorization": "Bearer mock-test-openid-agent-other"}

    body = client.post("/api/agent/chat", headers=other, json={"message": f"单号 {order_no} 好了吗"}).json()
    assert "没查到单号" in body["reply"]
    assert amount not in body["reply"] and "废铁" not in body["reply"]

    body = client.post("/api/agent/chat", headers=other, json={"message": "我的单到哪了"}).json()
    assert "还没有订单" in body["reply"] and "上门收" in body["reply"]


def test_order_query_with_empty_price_list(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    order_no, _ = _seed_done_order(client, db_connection)
    _clear(db_connection)  # 清空价目，订单仍在
    body = client.post("/api/agent/chat", headers=USER, json={"message": "我的单到哪了"}).json()
    assert order_no in body["reply"] and "已完成" in body["reply"]
    assert "价目还没更新" not in body["reply"]


def test_llm_executes_get_order_tool(client, db_connection, monkeypatch):
    _clear(db_connection)
    _set_site(db_connection)
    order_no, amount = _seed_done_order(client, db_connection)
    _patch_llm_settings(monkeypatch)
    seen_args: list[dict] = []

    class OrderClient(FakeChatClient):
        def chat(self, messages, tools=None, execute=None, max_rounds=4):
            self.calls.append({"messages": messages, "tools": tools})
            seen_args.append(json.loads(execute("get_order", {"order_no": order_no.lower()})))
            return f"你的单 {order_no} 已完成，实际结算 ¥{amount}（现金）。"

    fake = OrderClient()
    monkeypatch.setattr("app.routers.agent.ChatClient", lambda **kwargs: fake)
    # 无强订单关键词的口语查单走 LLM 工具循环；含「单号/订单」的强意图已在引擎层确定性短路
    body = client.post("/api/agent/chat", headers=USER, json={"message": "我那个旧空调的钱到了吗"}).json()
    assert body["reply"] == f"你的单 {order_no} 已完成，实际结算 ¥{amount}（现金）。"
    assert body["card"] is None
    assert seen_args[0][0]["order_no"] == order_no and seen_args[0][0]["status_text"] == "已完成"
    assert seen_args[0][0]["total_estimated"] is None, "已结算单不再返回可能过期的预估合计"


def test_llm_empty_order_tool_output_not_attached_with_card():
    """引擎层：LLM 调 get_order 返回 [] 时原样交给模型，且回复不挂草稿卡片。"""
    items = [
        {"category_id": 1, "category_name": "旧空调", "parent_name": "家电",
         "unit_price": "150.00", "unit": "台", "pricing_type": "unit"},
    ]
    calls: list[tuple] = []

    def fake_lookup(no, st, latest_settled=False):
        calls.append((no, st, latest_settled))
        return []

    class Recorder:
        def chat(self, messages, tools=None, execute=None, max_rounds=4):
            assert [t["function"]["name"] for t in tools] == ["get_today_prices", "get_order"]
            assert json.loads(execute("get_order", {"order_no": "单号r20990101-1"})) == []
            assert json.loads(execute("get_order", {"order_no": " ", "status": "bogus"})) == []
            assert json.loads(execute("get_order", {"latest_settled": True})) == []
            assert json.loads(execute("get_order", {})) == []
            with pytest.raises(ValueError):
                execute("unknown_tool", {})
            return "没查到这单，请到「订单」页核对单号。"

    reply, called = engine._llm_reply("我那个单怎样了", items, Recorder(), "test", order_lookup=fake_lookup)
    assert reply == "没查到这单，请到「订单」页核对单号。"
    assert called is True
    assert calls[0] == ("R20990101-1", None, False)
    assert calls[2] == (None, None, True)


def test_strong_order_intent_short_circuits_llm(client, db_connection, monkeypatch):
    _clear(db_connection)
    _set_site(db_connection)
    order_no, amount = _seed_done_order(client, db_connection)
    _patch_llm_settings(monkeypatch)
    fake = FakeChatClient()
    monkeypatch.setattr("app.routers.agent.ChatClient", lambda **kwargs: fake)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "单号R20261211-9999好了吗"}).json()
    assert "没查到单号 R20261211-9999" in body["reply"]
    assert len(fake.calls) == 0


def test_llm_hallucinated_order_fact_falls_back_to_rule(client, db_connection, monkeypatch):
    _clear(db_connection)
    _set_site(db_connection)
    order_no, amount = _seed_done_order(client, db_connection)
    _patch_llm_settings(monkeypatch)
    hallucinated = f"你的单 {order_no} 已完成，实际结算 ¥999.00（现金）。"
    monkeypatch.setattr("app.routers.agent.ChatClient", lambda **kwargs: FakeChatClient(reply=hallucinated))
    body = client.post("/api/agent/chat", headers=USER, json={"message": "我那个旧空调的钱到了吗"}).json()
    assert "¥999.00" not in body["reply"]
    assert "150.00" in body["reply"], "幻觉查单被拦截后降级为安全的规则引擎回复"


def test_llm_card_suppressed_when_get_order_called():
    """口语查单未触发强意图正则时，只要 LLM 调过 get_order，就不挂按件草稿卡片。"""
    items = [
        {"category_id": 1, "category_name": "旧空调", "parent_name": "家电",
         "unit_price": "150.00", "unit": "台", "pricing_type": "unit"},
    ]

    class Recorder:
        def chat(self, messages, tools=None, execute=None, max_rounds=4):
            execute("get_order", {})
            return "你有一单旧空调已完成，实际结算 ¥150.00。"

    res = engine.answer_with_llm("我那个旧空调钱到了吗", items, Recorder(), order_lookup=lambda no, st, ls=False: [])
    assert res["card"] is None


def test_order_numeric_tail_and_status_filter(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    order_no, amount = _seed_done_order(client, db_connection)
    tail = order_no.rsplit("-", 1)[1].lstrip("0")
    body = client.post("/api/agent/chat", headers=USER, json={"message": f"尾号 {tail} 好了吗"}).json()
    assert order_no in body["reply"] and "已完成" in body["reply"]

    _seed_today_extra_pending(client, db_connection)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "我已完成的那单"}).json()
    assert order_no in body["reply"] and "已完成" in body["reply"]

    body = client.post("/api/agent/chat", headers=USER, json={"message": "我的待接单订单"}).json()
    assert "待接单" in body["reply"]


def test_latest_settled_behind_three_pending(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    order_no, amount = _seed_done_order(client, db_connection)
    for _ in range(3):
        _seed_today_extra_pending(client, db_connection)
    body = client.post("/api/agent/chat", headers=USER, json={"message": "上次结算多少钱"}).json()
    assert order_no in body["reply"] and f"实际结算 ¥{amount}" in body["reply"]


def test_pickup_time_slot_shown_and_pii_sanitized(client, db_connection):
    from app.models.entities import User
    from app.routers.agent import _make_order_lookup

    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    _seed_today(db_connection, _DEFAULT_ROWS)
    no_ok = _seed_today_extra_pending(client, db_connection, time_slot="上午 09:00-11:00")
    no_bad = _seed_today_extra_pending(client, db_connection, time_slot="我家在幸福路3栋，09:00-11:00来")

    body = client.post("/api/agent/chat", headers=USER, json={"message": f"单号 {no_ok} 什么时候来"}).json()
    assert "预约 上午 09:00-11:00" in body["reply"]

    user = db_connection.query(User).filter_by(openid="mock-test-openid-agent").one()
    rows = {r["order_no"]: r for r in _make_order_lookup(db_connection, user)(None, None, False)}
    assert rows[no_ok]["time_slot"] == "上午 09:00-11:00"
    assert rows[no_bad]["time_slot"] is None, "夹带地址的自由文本 time_slot 不得进入 LLM 上下文"


def test_external_market_phrase_not_hijacked_by_category_name(client, db_connection):
    _clear(db_connection)
    _seed_today(db_connection, _DEFAULT_ROWS + [("金属", "废铜", "weight", "45.00")])
    _set_site(db_connection, provider="rule")
    body = client.post("/api/agent/chat", headers=USER, json={"message": "今天铜期货涨了吗"}).json()
    assert "只熟悉本站的回收价" in body["reply"]
    assert "45.00" not in body["reply"]

    body = client.post("/api/agent/chat", headers=USER, json={"message": "废铜回收多少钱"}).json()
    assert "¥45.00/kg" in body["reply"]


def test_agent_order_card_exposes_order_id_and_verify_code(client, db_connection):
    _clear(db_connection)
    _set_site(db_connection, provider="rule")
    _seed_today(db_connection, _DEFAULT_ROWS)
    cat = db_connection.query(Category).join(PriceItem, PriceItem.category_id == Category.id).filter(PriceItem.unit_price == Decimal("1.50")).first()
    created = client.post("/api/orders", headers=USER, json={
        "type": "dropoff", "items": [{"category_id": cat.id, "weight": "2.00"}],
    })
    assert created.status_code == 200, created.text
    order = created.json()

    body = client.post("/api/agent/chat", headers=USER, json={"message": f"查一下我的订单 {order['order_no']}"}).json()
    card = body.get("order_card")
    assert card is not None, "查单意图回复必须带结构化 order_card 供前端点击跳详情"
    assert card["order_id"] == order["id"]
    assert card["order_no"] == order["order_no"]
    assert card["verify_code"] == order["verify_code"]
    assert card["status"] == "pending" and card["status_text"] == "待接单"
    assert "contact_phone" not in card and "address" not in card

    price_body = client.post("/api/agent/chat", headers=USER, json={"message": "废铁多少钱"}).json()
    assert price_body.get("order_card") is None
