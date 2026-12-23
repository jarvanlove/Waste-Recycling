import re
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.agent.client import ChatClient
from app.agent.engine import OrderLookup, _order_intent, answer, answer_with_candidates
from app.agent.providers import creds, resolve_model
from app.config import Settings, get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Category, Order, OrderItem, PriceItem, Settlement, SiteSettings, User
from app.routers.prices import _latest_price_list

# site_settings 行缺失时的引擎默认（与 entities.py 列默认同源同值：主用 MiniMax、DeepSeek 为备）
_LLM_DEFAULTS = {"provider": "minimax", "primary_model": "", "backup_model": "", "auto_refresh": False}
_OTHER = {"minimax": "deepseek", "deepseek": "minimax"}
_ORDER_TYPE_TEXT = {"pickup": "上门收", "dropoff": "送到站", "walkin": "到店散单"}
_ORDER_STATUS_TEXT = {"pending": "待接单", "accepted": "已接单", "done": "已完成", "cancelled": "已取消"}
_SETTLE_METHOD_TEXT = {"wechat_transfer": "微信转账", "cash": "现金"}
_ORDER_STATUSES = {"pending", "accepted", "done", "cancelled"}
# time_slot 是用户自由文本，只允许「09:00-11:00」类时间窗进入 LLM 上下文，防夹带住址/电话
_SAFE_TIME_SLOT_RE = re.compile(r"^.{0,8}?\d{1,2}:\d{2}\s*[–—-]\s*\d{1,2}:\d{2}$")


def _make_order_lookup(db: Session, user: User) -> OrderLookup:
    """只读查当前登录用户本人的订单（最多 3 单，批量查明细与结算，不带住址 PII）。

    散客单 user_id=None 与他人的单号都天然被 user_id 过滤排除（无存在性预言）。
    """

    def lookup(order_no: str | None = None, status: str | None = None, latest_settled: bool = False) -> list[dict]:
        stmt = select(Order).where(Order.user_id == user.id)
        single = bool(order_no) or latest_settled
        if order_no:
            order_no = order_no.strip().upper()
            conds = [Order.order_no == order_no]
            if order_no.isdigit() and len(order_no) <= 10:
                conds.append(Order.id == int(order_no))
            stmt = stmt.where(or_(*conds))
        elif latest_settled:
            stmt = (
                stmt.join(Settlement, Settlement.order_id == Order.id)
                .order_by(Settlement.created_at.desc(), Settlement.id.desc())
            )
        elif status in _ORDER_STATUSES:
            stmt = stmt.where(Order.status == status)
        if not latest_settled or order_no:
            stmt = stmt.order_by(Order.created_at.desc(), Order.id.desc())
        orders = db.scalars(stmt.limit(1 if single else 3)).all()
        if not orders:
            return []
        order_ids = [o.id for o in orders]
        items_by_order: dict[int, list[str]] = {}
        totals: dict[int, Decimal] = {}
        for item, cat_name in db.execute(
            select(OrderItem, Category.name)
            .join(Category, Category.id == OrderItem.category_id)
            .where(OrderItem.order_id.in_(order_ids))
            .order_by(OrderItem.id)
        ).all():
            if item.pricing_type == "unit":
                items_by_order.setdefault(item.order_id, []).append(f"{cat_name}{item.quantity}台")
            else:
                weight_text = f"{item.weight:f}"
                if "." in weight_text:
                    weight_text = weight_text.rstrip("0").rstrip(".")
                items_by_order.setdefault(item.order_id, []).append(f"{cat_name}{weight_text}kg")
            totals[item.order_id] = totals.get(item.order_id, Decimal("0")) + (item.amount or Decimal("0"))
        settle_by_order: dict[int, Settlement] = {}
        for s in db.scalars(
            select(Settlement).where(Settlement.order_id.in_(order_ids)).order_by(Settlement.id.desc())
        ).all():
            settle_by_order.setdefault(s.order_id, s)
        out = []
        for o in orders:
            s = settle_by_order.get(o.id)
            slot = o.time_slot if o.time_slot and len(o.time_slot) <= 30 and _SAFE_TIME_SLOT_RE.match(o.time_slot) else None
            out.append({
                "order_id": o.id,
                "order_no": o.order_no,
                "verify_code": o.verify_code,
                "type": o.type,
                "type_text": _ORDER_TYPE_TEXT.get(o.type, o.type),
                "status": o.status,
                "status_text": _ORDER_STATUS_TEXT.get(o.status, o.status),
                "created_at": o.created_at.strftime("%Y-%m-%d %H:%M") if o.created_at else "",
                "time_slot": slot,
                "items_summary": "；".join(items_by_order.get(o.id, [])),
                # 结算覆盖 OrderItem 行，已结算单不再展示可能过期的预估合计
                "total_estimated": None if s is not None else str(totals.get(o.id, Decimal("0"))),
                "settled_amount": str(s.amount) if s is not None else None,
                "settle_method": s.method if s is not None else None,
                "settle_method_text": _SETTLE_METHOD_TEXT.get(s.method, s.method) if s is not None else None,
                "settled_at": s.created_at.strftime("%Y-%m-%d %H:%M") if s is not None and s.created_at else None,
            })
        return out

    return lookup


def _llm_factories(row: SiteSettings | None, settings) -> list:
    """主备降级链惰性工厂：主用供应商在前、另一家自动为备；rule/未配置 key 的环节跳过。

    固定主备链由代码组织（用户选「谁当主」而非「要不要备」），满足容灾诉求；
    模型名留空 = 供应商默认，llm_auto_refresh=true 时调官方 /models 取最新。
    工厂在调用时才解析模型/构造 client（F6：备方目录故障不拖累主用首调）。
    """
    provider = row.llm_provider if row else _LLM_DEFAULTS["provider"]
    if provider == "rule":
        return []
    primary = row.llm_primary_model if row else _LLM_DEFAULTS["primary_model"]
    backup = row.llm_backup_model if row else _LLM_DEFAULTS["backup_model"]
    auto_refresh = row.llm_auto_refresh if row else _LLM_DEFAULTS["auto_refresh"]
    seq = [(provider, primary), (_OTHER[provider], backup)]

    def _make(name: str, model: str):
        def factory():
            got = creds(name, settings)
            if got is None:
                return None  # 未配置 key：跳过该候选，链上其余照常
            key, base = got
            return name, ChatClient(
                base_url=base, api_key=key,
                model=resolve_model(name, model, auto_refresh, settings),
            )
        return factory

    return [_make(name, model) for name, model in seq]

router = APIRouter()


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=200)


class CardOut(BaseModel):
    category_id: int
    category_name: str
    quantity: int
    price_text: str


class OrderCardOut(BaseModel):
    order_id: int | None = None
    order_no: str
    status: str
    status_text: str
    time_slot: str | None = None
    verify_code: str | None = None
    amount_text: str = ""


class ChatOut(BaseModel):
    reply: str
    card: CardOut | None = None
    order_card: OrderCardOut | None = None
    out_of_domain: bool = False


@router.post("/chat")
def chat(
    payload: ChatIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ChatOut:
    """报价问答：按 SiteSettings 引擎配置走主备 LLM 链（全败/纯规则配置 → 规则引擎兜底）。"""
    order_lookup = _make_order_lookup(db, user)
    if _order_intent(payload.message)[0]:
        return ChatOut(**answer(payload.message, [], order_lookup=order_lookup))
    price_list = _latest_price_list(db, date.today())
    items: list[dict] = []
    if price_list is not None:
        parent_cat = Category.__table__.alias("parent_cat")
        rows = db.execute(
            select(PriceItem, Category, parent_cat.c.name)
            .join(Category, Category.id == PriceItem.category_id)
            .outerjoin(parent_cat, Category.parent_id == parent_cat.c.id)
            .where(PriceItem.price_list_id == price_list.id)
        ).all()
        for price_item, category, parent_name in rows:
            items.append({
                "category_id": category.id,
                "category_name": category.name,
                "parent_name": parent_name or "",
                "unit_price": str(price_item.unit_price),
                "unit": price_item.unit,
                "pricing_type": category.pricing_type,
            })
    factories = _llm_factories(db.get(SiteSettings, 1), settings)
    if factories:
        result = answer_with_candidates(payload.message, items, factories, order_lookup=order_lookup)
    else:
        result = answer(payload.message, items, order_lookup=order_lookup)
    return ChatOut(**result)
