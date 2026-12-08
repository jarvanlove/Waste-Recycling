from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.client import ChatClient
from app.agent.engine import answer, answer_with_llm
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Category, PriceItem, User
from app.routers.prices import _latest_price_list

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
def chat(payload: ChatIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ChatOut:
    """报价问答：已配置 OPENAI_* 走 LLM（规则兜底），否则纯规则引擎。"""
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
    settings = get_settings()
    if settings.openai_api_key and settings.openai_base_url:
        client = ChatClient(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model=settings.openai_model,
        )
        result = answer_with_llm(payload.message, items, client)
    else:
        result = answer(payload.message, items)
    return ChatOut(**result)
