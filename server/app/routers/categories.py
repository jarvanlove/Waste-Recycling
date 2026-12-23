from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.constants import MIXED_STAGING_NAME
from app.models.entities import (
    Category,
    InventoryFlow,
    Order,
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
    """撞名检查：大类间不可同名；叶子名全站唯一。
    0.12.0 起下单页已按 category_id 选品（名字仅展示），此约束不再为选品正确性兜底，
    保留为数据卫生约束：价目/结算台/问一问回复全按名展示，同名会人眼串行；
    且与 seed 全局 upsert、问一问按名 containment 匹配语义对齐。"""
    stmt = select(Category).where(Category.name == name)
    stmt = stmt.where(Category.parent_id.is_(None) if parent_id is None else Category.parent_id.isnot(None))
    for existing in db.scalars(stmt):
        if existing.id != exclude_id:
            scope = "大类" if parent_id is None else "品类"
            raise HTTPException(422, detail=f"已存在同名{scope}「{name}」")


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
            unit=cat.unit or ("台" if cat.pricing_type == "unit" else "kg"),
        )
        for cat, _ in rows
    ]
    return CategoriesTreeOut(items=items)


@router.post("")
def create_category(payload: CategoryIn, db: Session = Depends(get_db)) -> CategoryOut:
    if payload.parent_id is None:
        _check_name_taken(db, payload.name, None)
        sort = (db.scalar(select(func.max(Category.sort)).where(Category.parent_id.is_(None))) or 0) + 1
        category = Category(name=payload.name, parent_id=None, pricing_type="weight", sort=sort, unit="kg")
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
        unit_val = "kg" if payload.pricing_type == "weight" else (payload.unit or "台")
        category = Category(name=payload.name, parent_id=parent.id, pricing_type=payload.pricing_type, sort=sort, unit=unit_val)
    db.add(category)
    db.commit()
    return CategoryOut(
        id=category.id, name=category.name, parent_id=category.parent_id,
        pricing_type=category.pricing_type, sort=category.sort,
        has_refs=False, child_count=0, unit=category.unit or ("kg" if category.pricing_type == "weight" else "台"),
    )


@router.put("/{cid}")
def update_category(cid: int, payload: CategoryUpdateIn, db: Session = Depends(get_db)) -> CategoryOut:
    category = db.get(Category, cid)
    if category is None:
        raise HTTPException(404, detail=f"品类不存在: {cid}")
    if category.name == MIXED_STAGING_NAME:
        raise HTTPException(422, detail=f"系统内置品类「{MIXED_STAGING_NAME}」不可改名、改型或调整单位")
    unit_changed = False
    if payload.name is not None and payload.name != category.name:
        _check_name_taken(db, payload.name, category.parent_id, exclude_id=cid)
        category.name = payload.name
    if payload.pricing_type is not None and payload.pricing_type != category.pricing_type:
        # 未完成的订单按旧计价方式快照开单（称重台按重预填），改型会让结算台 422：
        # 先完成/取消订单再改型，把隐性断链变成明确拒绝
        open_items = db.scalar(
            select(func.count(OrderItem.id))
            .join(Order, OrderItem.order_id == Order.id)
            .where(OrderItem.category_id == cid, Order.status.in_(["pending", "accepted"]))
        )
        if open_items:
            raise HTTPException(422, detail="该品类存在未完成的订单，请先完成或取消订单再修改计价方式")
        # 0.15.0 存量守卫（0.11.0 审查登记）：已有库存流水（kg 或台）改型会让结余口径静默错乱
        flow_rows = db.scalar(
            select(func.count(InventoryFlow.id)).where(InventoryFlow.category_id == cid)
        )
        if flow_rows:
            raise HTTPException(status_code=422, detail="该品类已有库存流水，变更计价方式会混淆结余口径；请新建品类，或保持原计价方式")
        category.pricing_type = payload.pricing_type
        # 只同步真正属于今天的价目（_latest_price_list 会回退历史列表，历史计量是快照不动）；
        # 消除最显眼的 kg/台 错位
        today = date.today()
        price_list = _latest_price_list(db, today)
        if price_list is not None and price_list.effective_date == today.isoformat():
            db.execute(
                update(PriceItem)
                .where(PriceItem.price_list_id == price_list.id, PriceItem.category_id == cid)
                .values(unit="台" if payload.pricing_type == "unit" else "kg")
            )
        category.unit = "台" if payload.pricing_type == "unit" else "kg"
        unit_changed = True
    if payload.unit is not None:
        target_pt = payload.pricing_type or category.pricing_type
        if target_pt == "weight" and payload.unit != "kg":
            raise HTTPException(422, detail="按重计价的品类计价单位固定为 kg")
        if category.unit != payload.unit:
            category.unit = payload.unit
            unit_changed = True
    if unit_changed:
        today = date.today()
        price_list = _latest_price_list(db, today)
        if price_list is not None and price_list.effective_date == today.isoformat():
            db.execute(
                update(PriceItem)
                .where(PriceItem.price_list_id == price_list.id, PriceItem.category_id == cid)
                .values(unit=category.unit or ("kg" if category.pricing_type == "weight" else "台"))
            )
    db.commit()
    counts = _ref_counts(db)
    return CategoryOut(
        id=category.id, name=category.name, parent_id=category.parent_id,
        pricing_type=category.pricing_type, sort=category.sort,
        has_refs=any(counts.get(cid, {}).values()),
        child_count=counts.get(cid, {}).get("child", 0),
        unit=category.unit or ("kg" if category.pricing_type == "weight" else "台"),
    )


@router.delete("/{cid}")
def delete_category(cid: int, db: Session = Depends(get_db)) -> dict:
    category = db.get(Category, cid)
    if category is None:
        raise HTTPException(404, detail=f"品类不存在: {cid}")
    if category.name == MIXED_STAGING_NAME:
        raise HTTPException(422, detail=f"系统内置品类「{MIXED_STAGING_NAME}」用于混装暂存记账，不可删除")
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
    try:
        db.commit()
    except IntegrityError:
        # 并发窗口：检查后被新引用（如新建子品类）→ FK 拦截，回 409 而非裸 500
        db.rollback()
        raise HTTPException(409, detail="品类正被其他数据引用，请刷新后重试")
    return {"ok": True}
