"""Agent 问一问：规则引擎兜底 + LLM 增强（0.10.0 接线，规则兜底语义不变）。

answer() 是纯函数（可注入只读 order_lookup）：消息 + 今日价目 → 报价文案 / 按件草稿卡片 / 查单回复。
answer_with_llm() 用 agent.client.ChatClient 驱动、get_today_prices / get_order tool 查价与查单，
LLM 只负责自然语言回复；草稿卡片仍由 _draft_card 的规则匹配生成（金额不经过 LLM）。
LLM 任何异常 → logging.warning + 回退 answer()，接口契约不变。

匹配 = 品类名 containment + 括号别名的派生命中（「黄板纸（纸皮）」可被
「黄板纸（纸皮）」「黄板纸」「纸皮」三种问法命中），不写死全站别名表 ——
品类树是站长自定义的，引擎跟着价目走。
"""
import json
import logging
import re
from collections.abc import Callable

from app.agent.tools import TOOL_SPECS

# (order_no, status, latest_settled) -> 当前用户名下最多 3 单的精简字典；引擎不依赖 SQLAlchemy，由路由注入
OrderLookup = Callable[[str | None, str | None, bool], list[dict]]

_SYSTEM_PROMPT = (
    "你是废品回收站的报价与订单助手，居民在手机上随口问价、查自己的单。铁律：\n"
    "1. 任何价格必须调用 get_today_prices 查询，禁止凭记忆编造价格；\n"
    "2. 报价一律以实际称重日价为准；\n"
    "3. 按件品类可按「单价×数量」给预估；\n"
    "4. 纯文本口语化输出，一两句话说清，禁用 Markdown（不要 **加粗**、# 标题、- 列表符号），多信息用换行或顿号；\n"
    "5. 遇到金价、股票、天气等非回收问题，说明自己只报本站回收品类价、没有外部实时行情来源，"
    "绝不编造外部价格，并引导居民问回收价或点「上门收/送到站」下单；\n"
    "6. 问订单进度或结算金额时，必须调用 get_order 查询当前用户本人的订单（问「上次结算」传 latest_settled=true），"
    "按返回的 status_text、total_estimated、settled_amount 如实简短回答："
    "问「到哪了」先答最新一单状态与预约时间，更早的单一句带过，不逐条堆砌；"
    "工具返回 [] 表示没查到，引导到「订单」页核对单号，禁止编造订单状态、时间或金额。"
)

_QTY_WORDS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_ORDER_STATUSES = ("pending", "accepted", "done", "cancelled")
_STATUS_TEXT_CN = {"pending": "待接单", "accepted": "已接单", "done": "已完成", "cancelled": "已取消"}
# 不用 \b：汉字在 Python re 里也是 \w，「单号R20261209-4820好了吗」两侧并无词边界；尾号位数不设上限
_ORDER_NO_RE = re.compile(r"(?<![A-Za-z0-9])R(\d{8})-(\d+)(?!\d)", re.IGNORECASE)
_NUMERIC_NO_RE = re.compile(r"(?:单号|尾号)\s*(\d{1,10})(?!\d)")
# 强订单意图：不含裸「预约/下单/上门」，避免「预约上门多少钱」被误判为查单
_STRONG_ORDER_RE = re.compile(
    r"(单号|订单|我的单|我那个单|那个单|的那单|单子|预约单|上门单|"
    r"上次结算|上回结算|上次.{0,4}结了|结了|师傅.{0,6}(接单|上门|到哪|过来))"
)
_WANTS_SETTLEMENT_RE = re.compile(r"(上次|上回|结算|结了|收了|收走)")
_LOCAL_PRICE_INTENT_RE = re.compile(r"(回收|收不收|多少钱|什么价|今日价|报价|怎么算|怎么收费)")
# 模型未查工具却直接报订单事实时的拦截特征（治「tool_choice=auto 跳过 get_order 编实付」）
_ORDER_FACT_RE = re.compile(r"(单号\s*R\d|实付|实际结算|已结算|已完成|待接单|已接单)")
# 外部行情/天气确定性拦截：不写死单字「金」，避免将来新增「废黄金」品类被误拦
_OUT_OF_DOMAIN_RE = re.compile(
    r"(今日金价|黄金价格|黄金现货|金价|股票|股价|股市|A股|大盘|基金|期货|比特币|汇率|油价|天气|下雨|下雪|气温|冷不冷|热不热)"
)
_OUT_OF_DOMAIN_REPLY = (
    "这个我真帮不上，金价、股票、天气这些外部行情我没有可靠来源，不敢乱报。"
    "我只熟悉本站的回收价，你可以问我「纸皮多少钱」「旧空调多少钱」，或点「上门收」「送到站」下单让师傅看货。"
)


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


def _draft_card(msg: str, items: list[dict]) -> dict | None:
    """按件单命中出下单草稿卡片；纯函数，LLM 成功后直接复用，不再触发 DB 查询。"""
    hits = _match(msg, items)
    if len(hits) == 1 and hits[0]["pricing_type"] == "unit":
        qty = _parse_qty(msg)
        amount = float(hits[0]["unit_price"]) * qty
        return {
            "category_id": hits[0]["category_id"],
            "category_name": hits[0]["category_name"],
            "quantity": qty,
            "price_text": f"预估 ¥{amount:.2f}",
        }
    return None


def _price_answer(msg: str, items: list[dict]) -> dict:
    hits = _match(msg, items)
    if not hits:
        parents = "、".join(dict.fromkeys(i["parent_name"] for i in items))
        return {
            "reply": f"这个我拿不准。今日价目有 {parents}，可以问我「旧空调多少钱」「纸皮呢」，或直接下单让师傅上门看货。",
            "card": None,
        }
    lines = [_line(h) for h in hits]
    return {"reply": "\n".join(lines) + "以实际称重日价为准。", "card": _draft_card(msg, items)}


def _order_intent(msg: str) -> tuple[bool, str | None]:
    """识别查单意图：完整单号 → 「单号/尾号+数字」→ 强意图词；裸数字与问价词单独不触发。"""
    no_match = _ORDER_NO_RE.search(msg)
    if no_match:
        return True, no_match.group(0).upper()
    num_match = _NUMERIC_NO_RE.search(msg)
    if num_match:
        return True, num_match.group(1)
    if _STRONG_ORDER_RE.search(msg):
        return True, None
    return False, None


def _status_from_msg(msg: str) -> str | None:
    for word, code in (("已完成", "done"), ("待接单", "pending"), ("已接单", "accepted"), ("已取消", "cancelled")):
        if word in msg:
            return code
    return None


def _is_pure_out_of_domain(msg: str, hits: list[dict]) -> bool:
    """含外部行情/天气词且没有明确的本地回收询价诉求时，确定性拦截（如「今天铜期货涨了吗」「铜陵天气」）。"""
    if not _OUT_OF_DOMAIN_RE.search(msg):
        return False
    return not (hits and _LOCAL_PRICE_INTENT_RE.search(msg))


def _format_order_row(row: dict, settled: bool = False) -> str:
    slot = f"，预约 {row['time_slot']}" if row.get("time_slot") else ""
    head = f"你的单 {row['order_no']}（{row['type_text']} · {row['status_text']}）{slot}"
    items = row.get("items_summary") or "明细见订单页"
    if row.get("settled_amount") is not None and (settled or row["status"] == "done"):
        method = f"（{row['settle_method_text']}）" if row.get("settle_method_text") else ""
        money = f"实际结算 ¥{row['settled_amount']}{method}"
    elif row["status"] == "cancelled":
        money = "已取消，未结算"
    elif row.get("total_estimated") is not None:
        money = f"预估 ¥{row['total_estimated']}，以实际称重日价结算"
    else:
        money = "金额见订单页"
    return f"{head}：{items}；{money}。"


def _answer_order(msg: str, order_no: str | None, order_lookup: OrderLookup) -> dict:
    wants_settled = order_no is None and bool(_WANTS_SETTLEMENT_RE.search(msg))
    status = None if order_no is not None else _status_from_msg(msg)
    try:
        rows = order_lookup(order_no, status, wants_settled)
    except Exception:
        logging.warning("agent order_lookup failed", exc_info=True)
        return {"reply": "订单查询暂时有点问题，请到「订单」页查看或稍后再试。", "card": None}
    if not rows:
        if order_no:
            return {"reply": f"没查到单号 {order_no} 的订单，可以到「订单」页核对单号，或电话问站长。", "card": None}
        if wants_settled:
            return {"reply": "你还没有已结算的订单哦。可以到「订单」页看待接单进度，或点「上门收」「送到站」下单。", "card": None}
        if status:
            return {"reply": f"你目前没有{_STATUS_TEXT_CN[status]}的订单哦。可以到「订单」页查看进度。", "card": None}
        return {"reply": "你名下还没有订单哦。想卖废品可以点「上门收」预约师傅，或「送到站」直接过秤。", "card": None}
    row0 = rows[0]
    amount_text = row0["settled_amount"] if row0.get("settled_amount") is not None else (row0.get("total_estimated") or "")
    order_card = {
        "order_id": row0.get("order_id"),
        "order_no": row0["order_no"],
        "status": row0["status"],
        "status_text": row0["status_text"],
        "time_slot": row0.get("time_slot"),
        "verify_code": row0.get("verify_code"),
        "amount_text": amount_text,
    }
    return {"reply": _format_order_row(row0, settled=wants_settled) + "可点击下方卡片看详情。", "card": None, "order_card": order_card}


def answer(message: str, items: list[dict], order_lookup: OrderLookup | None = None) -> dict:
    """items: 今日价目行 {category_id, category_name, parent_name, unit_price, unit, pricing_type}。

    判定顺序：查单意图（需注入 order_lookup）→ 纯域外行情拦截 → 品类命中 → 无价目提示 → 未命中大类兜底。
    """
    msg = (message or "").strip()
    if order_lookup is not None:
        matched, order_no = _order_intent(msg)
        if matched:
            return _answer_order(msg, order_no, order_lookup)
    hits = _match(msg, items) if items else []
    if _is_pure_out_of_domain(msg, hits):
        return {"reply": _OUT_OF_DOMAIN_REPLY, "card": None, "out_of_domain": True}
    if hits:
        return _price_answer(msg, items)
    if not items:
        return {"reply": "今日价目还没更新，请稍后再试或电话问站长。", "card": None}
    return _price_answer(msg, items)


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


def _llm_reply(
    message: str, items: list[dict], client, provider: str, order_lookup: OrderLookup | None = None
) -> tuple[str, bool] | None:
    """单次 LLM 调用：返回 (文本, 是否调用过 get_order)；异常记日志返回 None（交主备链决策）。"""
    allowed = {"get_today_prices"} | ({"get_order"} if order_lookup is not None else set())
    tools = [spec for spec in TOOL_SPECS if spec["function"]["name"] in allowed]
    get_order_called = False

    def execute(name: str, args: dict) -> str:
        nonlocal get_order_called
        args = args or {}
        if name == "get_today_prices":
            hits = _tool_match(str(args.get("category_name", "")), items)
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
        if name == "get_order" and order_lookup is not None:
            get_order_called = True
            raw_no = str(args.get("order_no") or "").strip().upper() or None
            if raw_no:
                m = _ORDER_NO_RE.search(raw_no)
                if m:
                    raw_no = m.group(0).upper()
            raw_status = str(args.get("status") or "").strip() or None
            if raw_status not in _ORDER_STATUSES:
                raw_status = None
            latest_settled = bool(args.get("latest_settled")) and raw_no is None
            rows = order_lookup(raw_no, raw_status if raw_no is None else None, latest_settled)
            return json.dumps(rows, ensure_ascii=False)
        raise ValueError(f"未注册的 agent 工具: {name}")

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": (message or "").strip()},
    ]
    try:
        text = client.chat(messages, tools=tools, execute=execute).strip()
        if not get_order_called and _ORDER_FACT_RE.search(text):
            raise ValueError("LLM 未调用 get_order 却陈述订单/结算事实")
        return text, get_order_called
    except Exception:
        logging.warning("agent llm %s failed, fallback to next", provider, exc_info=True)
        return None


def _llm_card(msg: str, items: list[dict], get_order_called: bool = False) -> dict | None:
    """订单问题不挂报价草稿卡片；纯函数计算，不重复触发 order_lookup 的 DB 查询。"""
    if get_order_called or _order_intent(msg)[0]:
        return None
    return _draft_card(msg, items)


def answer_with_llm(
    message: str, items: list[dict], client, order_lookup: OrderLookup | None = None
) -> dict:
    """LLM 生成回复；卡片仍走 _draft_card 规则匹配。任何 client 异常 → 回退规则引擎。"""
    msg = (message or "").strip()
    if order_lookup is not None and _order_intent(msg)[0]:
        return answer(msg, items, order_lookup=order_lookup)
    hits = _match(msg, items) if items else []
    if _is_pure_out_of_domain(msg, hits):
        return {"reply": _OUT_OF_DOMAIN_REPLY, "card": None, "out_of_domain": True}
    if not items:
        return answer(msg, items, order_lookup=order_lookup)
    result = _llm_reply(msg, items, client, provider="llm", order_lookup=order_lookup)
    if result is None:
        return answer(msg, items, order_lookup=order_lookup)
    reply, called_order = result
    return {"reply": reply, "card": _llm_card(msg, items, called_order)}


def answer_with_candidates(
    message: str, items: list[dict], factories: list, order_lookup: OrderLookup | None = None
) -> dict:
    """主备降级链（0.13.0）：按序调用惰性工厂 (provider, client)，全败 → 规则引擎兜底。

    工厂惰性化（对抗审查 F6）：备用供应商的模型解析/目录请求只在主用失败后才发生，
    健康主用不被故障备方的目录超时拖累；未配置 key 的工厂返回 None 跳过。卡片恒走规则匹配。
    """
    msg = (message or "").strip()
    # 查单意图与纯域外问题直接走 answer()：查单走确定性规则防幻觉，域外不烧 token 也绝不编造外部行情
    if order_lookup is not None and _order_intent(msg)[0]:
        return answer(msg, items, order_lookup=order_lookup)
    hits = _match(msg, items) if items else []
    if _is_pure_out_of_domain(msg, hits):
        return {"reply": _OUT_OF_DOMAIN_REPLY, "card": None, "out_of_domain": True}
    if not items:
        return answer(msg, items, order_lookup=order_lookup)
    for factory in factories:
        got = factory()
        if got is None:
            continue
        provider, client = got
        result = _llm_reply(msg, items, client, provider, order_lookup=order_lookup)
        if result is not None:
            reply, called_order = result
            return {"reply": reply, "card": _llm_card(msg, items, called_order)}
    return answer(msg, items, order_lookup=order_lookup)
