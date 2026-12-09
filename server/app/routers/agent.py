from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.client import ChatClient
from app.agent.engine import answer, answer_with_candidates
from app.agent.providers import creds, resolve_model
from app.config import Settings, get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Category, PriceItem, SiteSettings, User
from app.routers.prices import _latest_price_list

# site_settings 行缺失时的引擎默认（与 entities.py 列默认同源同值：主用 MiniMax、DeepSeek 为备）
_LLM_DEFAULTS = {"provider": "minimax", "primary_model": "", "backup_model": "", "auto_refresh": False}
_OTHER = {"minimax": "deepseek", "deepseek": "minimax"}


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


class ChatOut(BaseModel):
    reply: str
    card: CardOut | None = None


@router.post("/chat")
def chat(
    payload: ChatIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ChatOut:
    """报价问答：按 SiteSettings 引擎配置走主备 LLM 链（全败/纯规则配置 → 规则引擎兜底）。"""
    price_list = _latest_price_list(db, date.today())
    items: list[dict] = []
    if price_list is not None:
        rows = db.execute(
            select(PriceItem, Category)
            .join(Category, Category.id == PriceItem.category_id)
            .where(PriceItem.price_list_id == price_list.id)
        ).all()
        for price_item, category in rows:
            items.append({
                "category_id": category.id,
                "category_name": category.name,
                "parent_name": category.parent.name if category.parent else "",
                "unit_price": str(price_item.unit_price),
                "unit": price_item.unit,
                "pricing_type": category.pricing_type,
            })
    factories = _llm_factories(db.get(SiteSettings, 1), settings)
    if factories:
        result = answer_with_candidates(payload.message, items, factories)
    else:
        result = answer(payload.message, items)
    return ChatOut(**result)
