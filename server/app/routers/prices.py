from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Category, PriceItem, PriceList
from app.schemas import PriceItemOut, TodayPricesOut

router = APIRouter()


def _latest_price_list(db: Session, on_or_before: date) -> PriceList | None:
    """当天价目；无则回退最近一份历史价目。"""
    return db.scalar(
        select(PriceList)
        .where(PriceList.effective_date <= on_or_before.isoformat())
        .order_by(PriceList.effective_date.desc())
        .limit(1)
    )


def _items_of(db: Session, price_list: PriceList) -> list[PriceItemOut]:
    parent = Category.__table__.alias("parent")
    rows = db.execute(
        select(PriceItem, Category, parent.c.name)
        .join(Category, PriceItem.category_id == Category.id)
        .outerjoin(parent, Category.parent_id == parent.c.id)
        .where(PriceItem.price_list_id == price_list.id)
        .order_by(Category.sort)
    ).all()
    return [
        PriceItemOut(
            category_id=category.id,
            category_name=category.name,
            parent_name=parent_name,
            pricing_type=category.pricing_type,
            unit_price=item.unit_price,
            unit=item.unit,
        )
        for item, category, parent_name in rows
    ]


@router.get("/today")
def get_today_prices(db: Session = Depends(get_db)) -> TodayPricesOut:
    today = date.today()
    price_list = _latest_price_list(db, today)
    items = _items_of(db, price_list) if price_list else []
    return TodayPricesOut(date=today.isoformat(), items=items)
