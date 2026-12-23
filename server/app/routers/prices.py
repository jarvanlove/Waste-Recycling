from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.constants import MIXED_STAGING_NAME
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


def _prev_prices(db: Session, today: date) -> dict[int, Decimal]:
    """昨日（或更早最近一份）价目：涨跌对比基准。今日未发布时与现价同源，涨跌自然为平。"""
    prev_list = _latest_price_list(db, today - timedelta(days=1))
    if prev_list is None:
        return {}
    return {
        item.category_id: item.unit_price
        for item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == prev_list.id))
    }


def _items_of(db: Session, price_list: PriceList, prev: dict[int, Decimal]) -> list[PriceItemOut]:
    parent = Category.__table__.alias("parent")
    rows = db.execute(
        select(PriceItem, Category, parent.c.name)
        .join(Category, PriceItem.category_id == Category.id)
        .outerjoin(parent, Category.parent_id == parent.c.id)
        .where(PriceItem.price_list_id == price_list.id)
        .order_by(parent.c.sort, Category.sort)
    ).all()
    return [
        PriceItemOut(
            category_id=category.id,
            category_name=category.name,
            parent_name=parent_name,
            pricing_type=category.pricing_type,
            unit_price=item.unit_price,
            prev_price=prev.get(category.id, item.unit_price),
            unit=item.unit,
        )
        for item, category, parent_name in rows
    ]


@router.get("/today")
def get_today_prices(db: Session = Depends(get_db)) -> TodayPricesOut:
    today = date.today()
    price_list = _latest_price_list(db, today)
    prev = _prev_prices(db, today)
    items = _items_of(db, price_list, prev) if price_list else []
    return TodayPricesOut(
        date=today.isoformat(),
        effective_date=price_list.effective_date if price_list else None,
        items=items,
    )


def _category_rows(db: Session) -> list[CategoryPriceRow]:
    """全部叶子品类 + 当日（或最近）价目；未定价 unit_price 为 null。"""
    today = date.today()
    price_list = _latest_price_list(db, today)
    prev = _prev_prices(db, today)
    prices: dict[int, PriceItem] = {}
    if price_list:
        for item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == price_list.id)):
            prices[item.category_id] = item

    parent = Category.__table__.alias("parent")
    rows = db.execute(
        select(Category, parent.c.name)
        .outerjoin(parent, Category.parent_id == parent.c.id)
        .where(Category.parent_id.is_not(None), Category.name != MIXED_STAGING_NAME)
        .order_by(parent.c.sort, Category.sort)
    ).all()
    return [
        CategoryPriceRow(
            category_id=category.id,
            name=category.name,
            parent_name=parent_name,
            pricing_type=category.pricing_type,
            unit_price=prices[category.id].unit_price if category.id in prices else None,
            prev_price=prev.get(category.id),
            unit=(prices[category.id].unit or category.unit) if category.id in prices else category.unit,
        )
        for category, parent_name in rows
    ]


def _today_list(db: Session) -> PriceList | None:
    return db.scalar(select(PriceList).where(PriceList.effective_date == date.today().isoformat()))


def _categories_out(db: Session) -> CategoriesOut:
    pl = _latest_price_list(db, date.today())
    return CategoriesOut(
        date=date.today().isoformat(),
        published=_today_list(db) is not None,
        items=_category_rows(db),
        effective_date=pl.effective_date if pl is not None else None,
    )


def _materialize_today(db: Session) -> PriceList:
    """确保当天价目存在：把最近历史价目整体复制为当天副本（不写调价日志，发布/跨天首调共用）。"""
    price_list = _today_list(db)
    if price_list is not None:
        return price_list
    price_list = PriceList(effective_date=date.today().isoformat())
    db.add(price_list)
    db.flush()
    source = _latest_price_list(db, date.today() - timedelta(days=1))
    if source is not None:
        for old_item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == source.id)):
            db.add(PriceItem(
                price_list_id=price_list.id,
                category_id=old_item.category_id,
                unit_price=old_item.unit_price,
                unit=old_item.unit,
            ))
        db.flush()
    return price_list


@router.get("/categories")
def list_categories(db: Session = Depends(get_db), _: None = Depends(require_admin)) -> CategoriesOut:
    return _categories_out(db)


@router.post("/today/publish")
def publish_today(db: Session = Depends(get_db), _: None = Depends(require_admin)) -> CategoriesOut:
    """发布今日价目：物化当天完整价目，幂等；发布本身不产生调价记录。"""
    _materialize_today(db)
    db.commit()
    return _categories_out(db)


@router.put("/today")
def update_today_prices(payload: PriceUpdateIn, db: Session = Depends(get_db), _: None = Depends(require_admin)) -> CategoriesOut:
    if not payload.items:
        # 空提交不创建当天价目，避免屏蔽历史回退
        return _categories_out(db)

    # 跨天首次调价：先把最近历史价目物化为当天完整副本，再应用改动
    price_list = _materialize_today(db)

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
        target_unit = category.unit or ("台" if category.pricing_type == "unit" else "kg")
        if item is None:
            db.add(PriceItem(
                price_list_id=price_list.id,
                category_id=update.category_id,
                unit_price=update.unit_price,
                unit=target_unit,
            ))
        else:
            if item.unit_price != update.unit_price:
                db.add(PriceChangeLog(
                    price_item_id=item.id,
                    old_price=item.unit_price,
                    new_price=update.unit_price,
                ))
                item.unit_price = update.unit_price
            item.unit = target_unit
    db.commit()
    return _categories_out(db)


@router.get("/changes")
def list_price_changes(
    category_id: int | None = None,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
) -> PriceChangesOut:
    stmt = (
        select(PriceChangeLog, Category.name)
        .join(PriceItem, PriceChangeLog.price_item_id == PriceItem.id)
        .join(Category, PriceItem.category_id == Category.id)
        .order_by(PriceChangeLog.changed_at.desc(), PriceChangeLog.id.desc())
    )
    if category_id is not None:
        stmt = stmt.where(PriceItem.category_id == category_id)
    else:
        # 全品类记录供页面底部"调价记录"区使用，限量防全表拉取
        stmt = stmt.limit(100)
    rows = db.execute(stmt).all()
    return PriceChangesOut(items=[
        PriceChangeOut(
            category_name=category_name,
            old_price=log.old_price,
            new_price=log.new_price,
            changed_at=log.changed_at.isoformat(),
        )
        for log, category_name in rows
    ])
