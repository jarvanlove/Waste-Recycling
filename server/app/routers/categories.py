from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.models.entities import (
    Category,
    InventoryFlow,
    OrderItem,
    PriceItem,
    PriceList,
)
from app.routers.prices import _latest_price_list
from app.schemas import (
    CategoriesTreeOut,
    CategoryIn,
    CategoryOut,
    CategoryUpdateIn,
)

router = APIRouter()


def _ref_counts(db: Session) -> dict[int, dict[str, int]]:
    """每个品类的引用计数：价目/订单明细/库存流水/子品类。GET 置灰与 DELETE 检查同源。"""
    counts: dict[int, dict[str, int]] = {}

    def bump(cid: int, key: str, n: int) -> None:
        counts.setdefault(cid, {"price": 0, "order": 0, "flow": 0, "child": 0})[key] += n

    for cid, n in db.execute(
        select(PriceItem.category_id, func.count())
        .group_by(PriceItem.category_id)
    ):
        bump(cid, "price", n)
    for cid, n in db.execute(
        select(OrderItem.category_id, func.count())
        .group_by(OrderItem.category_id)
    ):
        bump(cid, "order", n)
    for cid, n in db.execute(
        select(InventoryFlow.category_id, func.count())
        .group_by(InventoryFlow.category_id)
    ):
        bump(cid, "flow", n)
    for pid, n in db.execute(
        select(Category.parent_id, func.count())
        .where(Category.parent_id.isnot(None))
        .group_by(Category.parent_id)
    ):
        bump(pid, "child", n)
    return counts


def _check_name_taken(db: Session, name: str, parent_id: int | None, exclude_id: int | None = None) -> None:
    stmt = select(Category).where(Category.name == name)
    stmt = stmt.where(Category.parent_id.is_(None) if parent_id is None else Category.parent_id == parent_id)
    for existing in db.scalars(stmt):
        if existing.id != exclude_id:
            scope = "大类" if parent_id is None else "该大类下"
            raise HTTPException(422, detail=f"{scope}已存在同名品类「{name}」")


@router.get("")
def list_categories(db: Session = Depends(get_db)) -> CategoriesTreeOut:
    counts = _ref_counts(db)
    Parent = aliased(Category)
    rows = db.execute(
        select(Category, Parent.sort.label("parent_sort"))
        .outerjoin(Parent, Category.parent_id == Parent.id)
        .order_by(Parent.sort.nullsfirst(), Category.parent_id.isnot(None), Category.sort)
    ).all()
    items = [
        CategoryOut(
            id=cat.id,
            name=cat.name,
            parent_id=cat.parent_id,
            pricing_type=cat.pricing_type,
            sort=cat.sort,
            has_refs=any(counts.get(cat.id, {}).values()),
            child_count=counts.get(cat.id, {}).get("child", 0),
        )
        for cat, _ in rows
    ]
    return CategoriesTreeOut(items=items)


@router.post("")
def create_category(payload: CategoryIn, db: Session = Depends(get_db)) -> CategoryOut:
    if payload.parent_id is None:
        _check_name_taken(db, payload.name, None)
        sort = (db.scalar(select(func.max(Category.sort)).where(Category.parent_id.is_(None))) or 0) + 1
        category = Category(name=payload.name, parent_id=None, pricing_type="weight", sort=sort)
    else:
        parent = db.get(Category, payload.parent_id)
        if parent is None:
            raise HTTPException(404, detail=f"品类不存在: {payload.parent_id}")
        if parent.parent_id is not None:
            raise HTTPException(422, detail="不支持三级分类，请选择大类")
        _check_name_taken(db, payload.name, parent.id)
        sort = (db.scalar(
            select(func.max(Category.sort)).where(Category.parent_id == parent.id)
        ) or 0) + 1
        category = Category(name=payload.name, parent_id=parent.id, pricing_type=payload.pricing_type, sort=sort)
    db.add(category)
    db.commit()
    return CategoryOut(
        id=category.id, name=category.name, parent_id=category.parent_id,
        pricing_type=category.pricing_type, sort=category.sort,
        has_refs=False, child_count=0,
    )


@router.put("/{cid}")
def update_category(cid: int, payload: CategoryUpdateIn, db: Session = Depends(get_db)) -> CategoryOut:
    category = db.get(Category, cid)
    if category is None:
        raise HTTPException(404, detail=f"品类不存在: {cid}")
    if payload.name is not None and payload.name != category.name:
        _check_name_taken(db, payload.name, category.parent_id, exclude_id=cid)
        category.name = payload.name
    if payload.pricing_type is not None and payload.pricing_type != category.pricing_type:
        category.pricing_type = payload.pricing_type
        # 同步当日价目 unit（kg/台），消除最显眼的计量错位；历史价目/流水快照不动
        today = _latest_price_list(db, date.today())
        if today is not None:
            db.execute(
                update(PriceItem)
                .where(PriceItem.price_list_id == today.id, PriceItem.category_id == cid)
                .values(unit="台" if payload.pricing_type == "unit" else "kg")
            )
    db.commit()
    counts = _ref_counts(db)
    return CategoryOut(
        id=category.id, name=category.name, parent_id=category.parent_id,
        pricing_type=category.pricing_type, sort=category.sort,
        has_refs=any(counts.get(cid, {}).values()),
        child_count=counts.get(cid, {}).get("child", 0),
    )


@router.delete("/{cid}")
def delete_category(cid: int, db: Session = Depends(get_db)) -> dict:
    category = db.get(Category, cid)
    if category is None:
        raise HTTPException(404, detail=f"品类不存在: {cid}")
    refs = _ref_counts(db).get(cid, {})
    parts = []
    if refs.get("price"):
        parts.append(f"价目 {refs['price']} 条")
    if refs.get("order"):
        parts.append(f"订单 {refs['order']} 条")
    if refs.get("flow"):
        parts.append(f"库存流水 {refs['flow']} 条")
    if refs.get("child"):
        parts.append(f"子品类 {refs['child']} 个")
    if parts:
        raise HTTPException(422, detail=f"品类仍被引用（{'、'.join(parts)}），请先清理")
    db.delete(category)
    db.commit()
    return {"ok": True}
