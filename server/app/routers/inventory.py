from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.models.entities import Category, InventoryFlow
from app.schemas import InventoryFlowOut, InventoryItemOut, InventoryOut

router = APIRouter()

_RECENT_LIMIT = 20


@router.get("")
def inventory(db: Session = Depends(get_db)) -> InventoryOut:
    Parent = aliased(Category)

    in_weight = case((InventoryFlow.direction == "in", InventoryFlow.weight), else_=0)
    in_qty = case((InventoryFlow.direction == "in", InventoryFlow.quantity), else_=0)
    in_at = case((InventoryFlow.direction == "in", InventoryFlow.created_at))

    rows = db.execute(
        select(
            Category.id,
            Category.name,
            Category.pricing_type,
            Parent.name.label("parent_name"),
            func.coalesce(func.sum(in_weight), 0).label("total_weight"),
            func.coalesce(func.sum(in_qty), 0).label("total_quantity"),
            func.max(in_at).label("last_in_at"),
        )
        .join(Parent, Parent.id == Category.parent_id)
        .join(InventoryFlow, InventoryFlow.category_id == Category.id)  # inner：只列有入库流水的品类
        .where(Category.parent_id.isnot(None))  # 只统计叶子品类（与结算口径一致）
        .group_by(Category.id, Parent.name)
        .order_by(Parent.name, Category.name)
    ).all()

    items = [
        InventoryItemOut(
            category_id=row.id,
            name=row.name,
            parent_name=row.parent_name,
            pricing_type=row.pricing_type,
            total_weight=Decimal(row.total_weight).quantize(Decimal("0.01")),
            total_quantity=int(row.total_quantity),
            last_in_at=row.last_in_at,
        )
        for row in rows
    ]

    recent_rows = db.execute(
        select(InventoryFlow, Category.name)
        .join(Category, Category.id == InventoryFlow.category_id)
        .where(InventoryFlow.direction == "in")
        .order_by(InventoryFlow.created_at.desc(), InventoryFlow.id.desc())
        .limit(_RECENT_LIMIT)
    ).all()
    recent = [
        InventoryFlowOut(
            id=flow.id,
            category_name=category_name,
            direction=flow.direction,
            weight=flow.weight,
            quantity=flow.quantity,
            note=flow.note,
            created_at=flow.created_at,
        )
        for flow, category_name in recent_rows
    ]

    return InventoryOut(
        total_categories=len(items),
        total_weight=sum((item.total_weight for item in items), Decimal("0")).quantize(Decimal("0.01")),
        total_quantity=sum(item.total_quantity for item in items),
        items=items,
        recent=recent,
    )
