from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import (
    Category,
    InventoryFlow,
    Order,
    OrderItem,
    PriceItem,
    Settlement,
)
from app.routers.prices import _latest_price_list
from app.schemas import SettlementCreateIn, SettlementOut, TodaySettlementOut

router = APIRouter()


def _prepare_items(db: Session, items_in, prices: dict[int, PriceItem]):
    """先整体校验并算金额（手改单价优先于价目），全部通过后才落库。"""
    prepared: list[tuple[Category, Decimal | None, int | None, Decimal, Decimal]] = []
    for item_in in items_in:
        category = db.get(Category, item_in.category_id)
        if category is None or category.parent_id is None:
            raise HTTPException(status_code=404, detail=f"品类不存在: {item_in.category_id}")
        if item_in.unit_price is not None:
            unit_price = item_in.unit_price
        else:
            price_item = prices.get(category.id)
            if price_item is None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」暂未定价，请手填单价")
            unit_price = price_item.unit_price
        if category.pricing_type == "weight":
            if item_in.weight is None or item_in.quantity is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按重计价，请填写称重")
            qty = item_in.weight
        else:
            if item_in.quantity is None or item_in.weight is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按件计价，请填写数量")
            qty = Decimal(item_in.quantity)
        amount = (unit_price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount > Decimal("99999999.99"):
            raise HTTPException(status_code=422, detail=f"品类「{category.name}」金额超出可受理范围，请核对")
        prepared.append((category, item_in.weight, item_in.quantity, unit_price, amount))
    return prepared


@router.post("")
def create_settlement(payload: SettlementCreateIn, db: Session = Depends(get_db)) -> SettlementOut:
    today = date.today()
    price_list = _latest_price_list(db, today)
    prices: dict[int, PriceItem] = {}
    if price_list is not None:
        for price_item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == price_list.id)):
            prices[price_item.category_id] = price_item

    order: Order | None = None
    if payload.order_id is not None:
        order = db.get(Order, payload.order_id)
        if order is None:
            raise HTTPException(status_code=404, detail="订单不存在")
        if order.status != "accepted":
            raise HTTPException(status_code=409, detail="只有已接单的订单才能称重结算")

    prepared = _prepare_items(db, payload.items, prices)
    total = sum((amount for *_, amount in prepared), Decimal("0")).quantize(Decimal("0.01"))
    if total > Decimal("99999999.99"):
        raise HTTPException(status_code=422, detail="合计金额超出可受理范围，请核对明细")

    if order is None:
        # 到店散客：一单到底，无状态流转（spec）
        order = Order(type="walkin", status="done", user_id=None)
        db.add(order)
        db.flush()
        order.order_no = f"R{today:%Y%m%d}-{order.id:04d}"
    else:
        # 上门单完成：实际称重明细整体替换预估明细
        db.execute(delete(OrderItem).where(OrderItem.order_id == order.id))
        result = db.execute(
            update(Order).where(Order.id == order.id, Order.status == "accepted").values(status="done")
        )
        if result.rowcount == 0:
            db.rollback()
            raise HTTPException(status_code=409, detail="只有已接单的订单才能称重结算")

    settlement = Settlement(order_id=order.id, method=payload.method, amount=total)
    db.add(settlement)
    db.flush()  # 拿 settlement.id；409 显式 rollback 分支已安全通过

    for category, weight, quantity, unit_price, amount in prepared:
        db.add(OrderItem(
            order_id=order.id,
            category_id=category.id,
            pricing_type=category.pricing_type,
            weight=weight,
            quantity=quantity,
            unit_price=unit_price,
            amount=amount,
        ))
        db.add(InventoryFlow(
            category_id=category.id,
            direction="in",
            weight=weight,
            quantity=quantity,
            settlement_id=settlement.id,
            note=f"{order.order_no} 结算入库",
        ))
    db.commit()
    return SettlementOut(order_id=order.id, order_no=order.order_no, amount=total, method=payload.method)


@router.get("/today")
def today_summary(db: Session = Depends(get_db)) -> TodaySettlementOut:
    today_start = datetime.combine(date.today(), time.min)
    rows = db.scalars(select(Settlement).where(Settlement.created_at >= today_start)).all()
    return TodaySettlementOut(
        count=len(rows),
        total=sum((row.amount for row in rows), Decimal("0")).quantize(Decimal("0.01")),
    )
