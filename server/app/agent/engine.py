"""Agent 问一问：规则引擎兜底 + LLM 增强（0.10.0 接线，规则兜底语义不变）。

answer() 是纯函数：消息 + 今日价目 → 报价文案 / 按件草稿卡片。
answer_with_llm() 用 agent.client.ChatClient 驱动、get_today_prices tool 查价，
LLM 只负责自然语言回复；草稿卡片仍由 answer() 的规则匹配生成（金额不经过 LLM）。
LLM 任何异常 → logging.warning + 回退 answer()，接口契约不变。

匹配 = 品类名 containment + 括号别名的派生命中（「黄板纸（纸皮）」可被
「黄板纸（纸皮）」「黄板纸」「纸皮」三种问法命中），不写死全站别名表 ——
品类树是站长自定义的，引擎跟着价目走。
"""
import json
import logging
import re

from app.agent.tools import TOOL_SPECS

_SYSTEM_PROMPT = (
    "你是废品回收站的报价助手，居民在手机上随口问价。铁律：\n"
    "1. 任何价格必须调用 get_today_prices 查询，禁止凭记忆编造价格；\n"
    "2. 报价一律以实际称重日价为准；\n"
    "3. 按件品类可按「单价×数量」给预估；\n"
    "4. 回答简短口语化，一两句话说清，不堆砌。"
)

_QTY_WORDS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _candidates(name: str) -> list[str]:
    out = [name]
    m = re.match(r"^(.*?)（(.+?)）$", name)
    if m:
        out += [m.group(1), m.group(2)]
    return out


def _match(message: str, items: list[dict]) -> list[dict]:
    """命中 = 消息含品类名或其括号别名。去重保序。"""
    hits: list[dict] = []
    for item in items:
        if any(c in message for c in _candidates(item["category_name"])):
            hits.append(item)
    return hits


def _parse_qty(message: str) -> int:
    m = re.search(r"(\d+)", message)
    if m:
        return min(int(m.group(1)), 9) if int(m.group(1)) >= 1 else 1
    for word, n in _QTY_WORDS.items():
        if f"{word}台" in message or f"{word}个" in message or f"{word}件" in message:
            return min(n, 9)
    return 1


def _line(item: dict) -> str:
    kind = "，按件一口价。" if item["pricing_type"] == "unit" else "，按称重计。"
    return f"{item['category_name']}今日 ¥{item['unit_price']}/{item['unit']}{kind}"


def answer(message: str, items: list[dict]) -> dict:
    """items: 今日价目行 {category_id, category_name, parent_name, unit_price, unit, pricing_type}。"""
    msg = (message or "").strip()
    if not items:
        return {"reply": "今日价目还没更新，请稍后再试或电话问站长。", "card": None}
    hits = _match(msg, items)
    if not hits:
        parents = "、".join(dict.fromkeys(i["parent_name"] for i in items))
        return {
            "reply": f"这个我拿不准。今日价目有 {parents}，可以问我「旧空调多少钱」「纸皮呢」，或直接下单让师傅上门看货。",
            "card": None,
        }
    lines = [_line(h) for h in hits]
    reply = "\n".join(lines) + "以实际称重日价为准。"
    card = None
    if len(hits) == 1 and hits[0]["pricing_type"] == "unit":
        qty = _parse_qty(msg)
        amount = float(hits[0]["unit_price"]) * qty
        card = {
            "category_id": hits[0]["category_id"],
            "category_name": hits[0]["category_name"],
            "quantity": qty,
            "price_text": f"预估 ¥{amount:.2f}",
        }
    return {"reply": reply, "card": card}


def _tool_match(query: str, items: list[dict]) -> list[dict]:
    """tool 查价用双向 containment：查询词含品类名，或品类名含查询词（「纸板」⊂「黄板纸」）。"""
    query = (query or "").strip()
    if not query:
        return []
    hits: list[dict] = []
    for item in items:
        if any(c in query or query in c for c in _candidates(item["category_name"])):
            hits.append(item)
    return hits


def _llm_reply(message: str, items: list[dict], client, provider: str) -> str | None:
    """单次 LLM 调用：tool 循环取文本；任何异常记日志返回 None（交主备链决策）。"""
    tools = [spec for spec in TOOL_SPECS if spec["function"]["name"] == "get_today_prices"]

    def execute(name: str, args: dict) -> str:
        hits = _tool_match(str((args or {}).get("category_name", "")), items)
        return json.dumps(
            [
                {
                    "category_name": h["category_name"],
                    "parent_name": h["parent_name"],
                    "unit_price": h["unit_price"],
                    "unit": h["unit"],
                    "pricing_type": h["pricing_type"],
                }
                for h in hits
            ],
            ensure_ascii=False,
        )

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": (message or "").strip()},
    ]
    try:
        return client.chat(messages, tools=tools, execute=execute)
    except Exception:
        logging.warning("agent llm %s failed, fallback to next", provider, exc_info=True)
        return None


def answer_with_llm(message: str, items: list[dict], client) -> dict:
    """LLM 生成回复；卡片仍走 answer() 规则匹配。任何 client 异常 → 回退规则引擎。"""
    if not items:
        return answer(message, items)
    reply = _llm_reply(message, items, client, provider="llm")
    if reply is None:
        return answer(message, items)
    return {"reply": reply, "card": answer(message, items)["card"]}


def answer_with_candidates(message: str, items: list[dict], factories: list) -> dict:
    """主备降级链（0.13.0）：按序调用惰性工厂 (provider, client)，全败 → 规则引擎兜底。

    工厂惰性化（对抗审查 F6）：备用供应商的模型解析/目录请求只在主用失败后才发生，
    健康主用不被故障备方的目录超时拖累；未配置 key 的工厂返回 None 跳过。卡片恒走规则匹配。
    """
    if not items:
        return answer(message, items)
    for factory in factories:
        got = factory()
        if got is None:
            continue
        provider, client = got
        reply = _llm_reply(message, items, client, provider)
        if reply is not None:
            return {"reply": reply, "card": answer(message, items)["card"]}
    return answer(message, items)
