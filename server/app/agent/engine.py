"""Agent 问一问：规则引擎报价问答（V1 确定性，不接 LLM）。

answer() 是纯函数：消息 + 今日价目 → 报价文案 / 按件草稿卡片。
V2 换 LLM 时由 agent.client.ChatClient 驱动、tools 查价，answer() 接口语义不变。

匹配 = 品类名 containment + 括号别名的派生命中（「黄板纸（纸皮）」可被
「黄板纸（纸皮）」「黄板纸」「纸皮」三种问法命中），不写死全站别名表 ——
品类树是站长自定义的，引擎跟着价目走。
"""
import re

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
