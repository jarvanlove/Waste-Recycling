"""Agent 问一问：规则引擎报价问答（V1 确定性，不接 LLM）。

answer() 是纯函数：消息 + 今日价目 → 报价文案 / 按件草稿卡片。
V2 换 LLM 时由 agent.client.ChatClient 驱动、tools 查价，answer() 接口语义不变。
"""
import re

# 口语别名 → 品类名（先归一再 containment 命中）
_ALIASES = {
    "纸皮": "黄板纸（纸皮）",
    "纸板": "黄板纸（纸皮）",
    "黄板纸": "黄板纸（纸皮）",
    "空调": "旧空调",
    "易拉罐": "易拉罐（铝）",
    "饮料瓶": "PET 饮料瓶",
    "塑料瓶": "PET 饮料瓶",
    "旧衣服": "旧衣物",
    "旧衣": "旧衣物",
    "书本": "书本纸",
    "书纸": "书本纸",
    "铁": "废铁",
    "杂塑料": "杂塑",
}
_QTY_WORDS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _match(message: str, items: list[dict]) -> list[dict]:
    """命中 = 消息含品类名，或别名归一后等于品类名。去重保序。"""
    hits: list[dict] = []
    for item in items:
        name = item["category_name"]
        if name in message:
            hits.append(item)
            continue
        for alias, target in _ALIASES.items():
            if alias in message and target == name:
                hits.append(item)
                break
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
