from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Category, Order, OrderItem, PriceItem, User
from app.routers.prices import _latest_price_list
from app.schemas import OrderCreateIn, OrderItemOut, OrderOut

router = APIRouter()


def _order_out(db: Session, order: Order) -> OrderOut:
    rows = db.execute(
        select(OrderItem, Category.name)
        .join(Category, OrderItem.category_id == Category.id)
        .where(OrderItem.order_id == order.id)
        .order_by(OrderItem.id)
    ).all()
    items = [
        OrderItemOut(
            category_id=item.category_id,
            category_name=name,
            pricing_type=item.pricing_type,
            weight=item.weight,
            quantity=item.quantity,
            unit_price=item.unit_price,
            amount=item.amount,
            unit="台" if item.pricing_type == "unit" else "kg",
        )
        for item, name in rows
    ]
    return OrderOut(
        id=order.id,
        order_no=order.order_no,
        type=order.type,
        status=order.status,
        time_slot=order.time_slot,
        address=order.address,
        created_at=order.created_at,
        items=items,
        total_estimated=sum((i.amount for i in items), Decimal("0")),
    )


@router.post("")
def create_order(
    payload: OrderCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> OrderOut:
    today = date.today()
    price_list = _latest_price_list(db, today)
    prices: dict[int, PriceItem] = {}
    if price_list is not None:
        for price_item in db.scalars(select(PriceItem).where(PriceItem.price_list_id == price_list.id)):
            prices[price_item.category_id] = price_item

    # 先整体校验并计算快照，全部通过后才落库，失败请求不留半成品订单
    prepared: list[tuple[Category, Decimal | None, int | None, Decimal, Decimal]] = []
    for item_in in payload.items:
        category = db.get(Category, item_in.category_id)
        if category is None or category.parent_id is None:
            raise HTTPException(status_code=404, detail=f"品类不存在: {item_in.category_id}")
        price_item = prices.get(category.id)
        if price_item is None:
            raise HTTPException(status_code=422, detail=f"品类「{category.name}」暂未定价，暂不能下单")
        if category.pricing_type == "weight":
            if item_in.weight is None or item_in.quantity is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按重计价，请填写估重")
            qty = item_in.weight
        else:
            if item_in.quantity is None or item_in.weight is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按件计价，请填写数量")
            qty = Decimal(item_in.quantity)
        amount = (price_item.unit_price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        prepared.append((category, item_in.weight, item_in.quantity, price_item.unit_price, amount))

    order = Order(
        type=payload.type,
        status="pending",
        user_id=user.id,
        address=payload.address if payload.type == "pickup" else None,
        time_slot=payload.time_slot if payload.type == "pickup" else None,
    )
    db.add(order)
    db.flush()
    order.order_no = f"R{today:%Y%m%d}-{order.id:04d}"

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
    db.commit()
    return _order_out(db, order)


@router.get("")
def list_orders():
    raise HTTPException(status_code=501, detail="not implemented")
