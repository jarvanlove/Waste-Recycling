from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Category, InventoryFlow, Sale
from app.schemas import SaleCreateIn, SaleOut

router = APIRouter()


def _balance(db: Session, category_id: int, pricing_type: str):
    """净结余 = SUM(direction=in) - SUM(direction=out)。单管理员低并发：同事务内 SUM 即可
    （与 inventory.py 读模型的 READ COMMITTED 取舍一致）。"""
    column = InventoryFlow.weight if pricing_type == "weight" else InventoryFlow.quantity
    return db.scalar(
        select(func.coalesce(func.sum(
            case((InventoryFlow.direction == "in", column), else_=-column)
        ), 0)).where(InventoryFlow.category_id == category_id)
    )


@router.post("")
def create_sale(payload: SaleCreateIn, db: Session = Depends(get_db)) -> SaleOut:
    """卖货登记：金额+摘要+方式；挂品类时同事务写出库流水（卖货即减库存，一笔两账）。"""
    category: Category | None = None
    if payload.category_id is not None:
        category = db.get(Category, payload.category_id)
        if category is None or category.parent_id is None:
            raise HTTPException(status_code=404, detail=f"品类不存在: {payload.category_id}")
        if category.pricing_type == "weight":
            if payload.weight is None or payload.quantity is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按重计价，请填写称重")
        else:
            if payload.quantity is None or payload.weight is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按件计价，请填写数量")
        balance = Decimal(_balance(db, category.id, category.pricing_type))
        if category.pricing_type == "weight":
            if payload.weight > balance:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」结余不足（结余 {balance} kg）")
        elif payload.quantity > int(balance):
            raise HTTPException(status_code=422, detail=f"品类「{category.name}」结余不足（结余 {int(balance)} 台）")
    sale = Sale(amount=payload.amount, memo=payload.memo, method=payload.method)
    db.add(sale)
    if category is not None:
        db.add(InventoryFlow(
            category_id=category.id,
            direction="out",
            weight=payload.weight,
            quantity=payload.quantity,
            settlement_id=None,
            note=f"卖货出库 · {payload.memo}",
        ))
    db.commit()
    db.refresh(sale)
    return SaleOut(
        id=sale.id,
        amount=sale.amount,
        memo=sale.memo,
        method=sale.method,
        created_at=sale.created_at,
    )
