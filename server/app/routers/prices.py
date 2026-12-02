from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.models.entities import Category, PriceChangeLog, PriceItem, PriceList
from app.schemas import (
    CategoriesOut,
    CategoryPriceRow,
    PriceChangeOut,
    PriceChangesOut,
    PriceItemOut,
    PriceUpdateIn,
    TodayPricesOut,
)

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


def _category_rows(db: Session) -> list[CategoryPriceRow]:
    """全部叶子品类 + 当日（或最近）价目；未定价 unit_price 为 null。"""
    today = date.today()
    price_list = _latest_price_list(db, today)
    prices: dict[int, PriceItem] = {}
    if price_list:
        for item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == price_list.id)):
            prices[item.category_id] = item

    parent = Category.__table__.alias("parent")
    rows = db.execute(
        select(Category, parent.c.name)
        .outerjoin(parent, Category.parent_id == parent.c.id)
        .where(Category.parent_id.is_not(None))
        .order_by(Category.parent_id, Category.sort)
    ).all()
    return [
        CategoryPriceRow(
            category_id=category.id,
            name=category.name,
            parent_name=parent_name,
            pricing_type=category.pricing_type,
            unit_price=prices[category.id].unit_price if category.id in prices else None,
            unit=prices[category.id].unit if category.id in prices else None,
        )
        for category, parent_name in rows
    ]


@router.get("/categories")
def list_categories(db: Session = Depends(get_db), _: None = Depends(require_admin)) -> CategoriesOut:
    return CategoriesOut(items=_category_rows(db))


@router.put("/today")
def update_today_prices(payload: PriceUpdateIn, db: Session = Depends(get_db), _: None = Depends(require_admin)) -> CategoriesOut:
    if not payload.items:
        # 空提交不创建当天价目，避免屏蔽历史回退
        return CategoriesOut(items=_category_rows(db))

    today = date.today()
    price_list = db.scalar(select(PriceList).where(PriceList.effective_date == today.isoformat()))
    if price_list is None:
        # 跨天首次调价：先把最近历史价目物化为当天完整副本，再应用改动
        price_list = PriceList(effective_date=today.isoformat())
        db.add(price_list)
        db.flush()
        source = _latest_price_list(db, today - timedelta(days=1))
        if source is not None:
            for old_item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == source.id)):
                db.add(PriceItem(
                    price_list_id=price_list.id,
                    category_id=old_item.category_id,
                    unit_price=old_item.unit_price,
                    unit=old_item.unit,
                ))
            db.flush()

    for update in payload.items:
        category = db.get(Category, update.category_id)
        if category is None or category.parent_id is None:
            raise HTTPException(status_code=404, detail=f"品类不存在或不可定价: {update.category_id}")
        item = db.scalar(
            select(PriceItem).where(
                PriceItem.price_list_id == price_list.id,
                PriceItem.category_id == update.category_id,
            )
        )
        if item is None:
            db.add(PriceItem(
                price_list_id=price_list.id,
                category_id=update.category_id,
                unit_price=update.unit_price,
                unit="台" if category.pricing_type == "unit" else "kg",
            ))
        elif item.unit_price != update.unit_price:
            db.add(PriceChangeLog(
                price_item_id=item.id,
                old_price=item.unit_price,
                new_price=update.unit_price,
            ))
            item.unit_price = update.unit_price
    db.commit()
    return CategoriesOut(items=_category_rows(db))


@router.get("/changes")
def list_price_changes(category_id: int, db: Session = Depends(get_db), _: None = Depends(require_admin)) -> PriceChangesOut:
    rows = db.scalars(
        select(PriceChangeLog)
        .join(PriceItem, PriceChangeLog.price_item_id == PriceItem.id)
        .where(PriceItem.category_id == category_id)
        .order_by(PriceChangeLog.changed_at.desc(), PriceChangeLog.id.desc())
    ).all()
    return PriceChangesOut(items=[
        PriceChangeOut(
            old_price=log.old_price,
            new_price=log.new_price,
            changed_at=log.changed_at.isoformat(),
        )
        for log in rows
    ])
