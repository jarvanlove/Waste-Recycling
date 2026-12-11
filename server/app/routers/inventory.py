from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.models.entities import Category, InventoryFlow
from app.schemas import InventoryFlowOut, InventoryItemOut, InventoryOut

router = APIRouter()


@router.get("")
def inventory(
    category_id: int | None = None,
    direction: Literal["in", "out"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> InventoryOut:
    Parent = aliased(Category)

    # 注意：汇总与最近入库列表是两个查询（READ COMMITTED 各自取快照），极端并发下同一响应
    # 可能相差一笔刚提交的结算；只读看板下次加载自愈，不为快照一致性引入第二条连接
    # （conftest 单事务测试架构与独立连接的 REPEATABLE READ 不兼容，成本大于收益）
    # 净结余语义（0.11.0 出库落地）：in − out；只列发生过入库的品类（HAVING 守卫：
    # 纯出库属数据异常，API 已不可能造出，保留排除以防 last_in_at 为 NULL 渲染炸）
    last_in = func.max(case((InventoryFlow.direction == "in", InventoryFlow.created_at)))
    rows = db.execute(
        select(
            Category.id,
            Category.name,
            Category.pricing_type,
            Parent.name.label("parent_name"),
            func.coalesce(func.sum(
                case((InventoryFlow.direction == "in", InventoryFlow.weight), else_=-InventoryFlow.weight)
            ), 0).label("total_weight"),
            func.coalesce(func.sum(
                case((InventoryFlow.direction == "in", InventoryFlow.quantity), else_=-InventoryFlow.quantity)
            ), 0).label("total_quantity"),
            last_in.label("last_in_at"),
        )
        .join(Parent, Parent.id == Category.parent_id)
        .join(InventoryFlow, InventoryFlow.category_id == Category.id)  # inner：只列有流水的品类
        .where(
            Category.parent_id.isnot(None),  # 只统计叶子品类（与结算口径一致）
        )
        .group_by(Category.id, Parent.name)
        .having(last_in.isnot(None))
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

    flow_conds = []
    if category_id is not None:
        flow_conds.append(InventoryFlow.category_id == category_id)
    if direction is not None:
        flow_conds.append(InventoryFlow.direction == direction)
    recent_total = db.scalar(
        select(func.count(InventoryFlow.id)).where(*flow_conds)
    ) or 0
    recent_rows = db.execute(
        select(InventoryFlow, Category.name)
        .join(Category, Category.id == InventoryFlow.category_id)
        .where(*flow_conds)
        .order_by(InventoryFlow.created_at.desc(), InventoryFlow.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    recent = [
        InventoryFlowOut(
            id=flow.id,
            category_name=category_name,
            direction=flow.direction,
            weight=flow.weight,
            quantity=flow.quantity,
            sale_id=flow.sale_id,
            note=flow.note,
            created_at=flow.created_at,
        )
        for flow, category_name in recent_rows
    ]

    total_weight = sum((item.total_weight for item in items), Decimal("0")).quantize(Decimal("0.01"))
    total_quantity = sum(item.total_quantity for item in items)
    return InventoryOut(
        total_categories=len(items),
        total_weight=total_weight,
        total_quantity=total_quantity,
        items=items,
        recent=recent,
        recent_total=recent_total,
        recent_page=page,
        recent_page_size=page_size,
    )
