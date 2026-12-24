import secrets
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.constants import MIXED_STAGING_NAME
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Category, Order, OrderItem, PriceItem, Settlement, User
from app.routers.prices import _latest_price_list
from app.schemas import OrderCreateIn, OrderItemOut, OrderOut, OrdersOut
from app.slots import resolve_slot

router = APIRouter()


def _unit_of_category(cat: Category) -> str:
    return cat.unit or ("台" if cat.pricing_type == "unit" else "kg")


def _order_out(db: Session, order: Order) -> OrderOut:
    rows = db.execute(
        select(OrderItem, Category)
        .join(Category, OrderItem.category_id == Category.id)
        .where(OrderItem.order_id == order.id)
        .order_by(OrderItem.id)
    ).all()
    items = [
        OrderItemOut(
            category_id=item.category_id,
            category_name=cat.name,
            pricing_type=item.pricing_type,
            weight=item.weight,
            quantity=item.quantity,
            unit_price=item.unit_price,
            amount=item.amount,
            unit=_unit_of_category(cat),
        )
        for item, cat in rows
    ]
    settlement = db.scalar(
        select(Settlement).where(
            Settlement.order_id == order.id, Settlement.voided_at.is_(None)
        ).order_by(Settlement.id.desc()).limit(1)
    )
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
        settled_amount=settlement.amount if settlement is not None else None,
        settle_method=settlement.method if settlement is not None else None,
        settled_at=settlement.created_at if settlement is not None else None,
        gross_amount=settlement.gross_amount if settlement is not None else None,
        discount_amount=(settlement.discount_amount or Decimal("0")) if settlement is not None else None,
        estimate_pending=any(i.pricing_type == "weight" and i.weight is None for i in items),
        settlement_id=settlement.id if settlement is not None else None,
        slot_date=order.slot_date,
        verify_code=order.verify_code,
        contact_name=order.contact_name or "",
        contact_phone=order.contact_phone or "",
        remark=order.remark or "",
        accepted_at=order.accepted_at,
        done_at=order.done_at,
        cancelled_at=order.cancelled_at,
    )


def _pick_phone(payload_phone: str | None, user: User | None, address: str | None) -> str:
    import re
    from app.constants import PHONE_RE, PHONE_SEARCH_RE
    if payload_phone:
        if not PHONE_RE.fullmatch(payload_phone):
            raise HTTPException(status_code=422, detail="手机号格式不正确，请填写 11 位手机号")
        return payload_phone
    if user is not None and user.phone and PHONE_RE.fullmatch(user.phone):
        return user.phone
    m = PHONE_SEARCH_RE.search(address or "")
    if m:
        return m.group(0)
    return ""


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
        if category.name == MIXED_STAGING_NAME:
            raise HTTPException(status_code=422, detail="混装统货请直接到站或电话联系站长称重")
        price_item = prices.get(category.id)
        if price_item is None:
            raise HTTPException(status_code=422, detail=f"品类「{category.name}」暂未定价，暂不能下单")
        if category.pricing_type == "weight":
            if payload.estimate_pending and item_in.weight is None and item_in.quantity is None:
                prepared.append((category, None, None, price_item.unit_price, Decimal("0.00")))
                continue
            if item_in.weight is None or item_in.quantity is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按重计价，请填写估重")
            qty = item_in.weight
        else:
            if item_in.quantity is None or item_in.weight is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按件计价，请填写数量")
            qty = Decimal(item_in.quantity)
        amount = (price_item.unit_price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount > Decimal("99999999.99"):
            raise HTTPException(status_code=422, detail=f"品类「{category.name}」金额超出可受理范围，请核对估重/数量")
        prepared.append((category, item_in.weight, item_in.quantity, price_item.unit_price, amount))

    contact_phone = _pick_phone(payload.contact_phone, user, payload.address if payload.type == "pickup" else None)
    if payload.type == "pickup" and not contact_phone:
        raise HTTPException(status_code=422, detail="上门收需要填写联系手机号，方便师傅到达前联系您")

    if payload.type == "pickup":
        slot_text, slot_date_str = resolve_slot(payload.time_slot, payload.slot_date)
    else:
        slot_text, slot_date_str = (payload.time_slot or None), payload.slot_date

    order = Order(
        type=payload.type,
        status="pending",
        user_id=user.id,
        address=payload.address if payload.type == "pickup" else None,
        time_slot=slot_text if payload.type == "pickup" else None,
        slot_date=slot_date_str if payload.type == "pickup" else None,
        contact_name=payload.contact_name or "",
        contact_phone=contact_phone,
        remark=payload.remark or "",
        verify_code=f"{secrets.randbelow(1000000):06d}",
    )
    db.add(order)
    db.flush()
    order.order_no = f"R{today:%Y%m%d}-{order.id:04d}"

    # 首次填写的手机号同步到用户资料，方便下次下单默认带出（不覆盖用户已有手机号）
    if contact_phone and not user.phone:
        user.phone = contact_phone
        if not user.nickname and payload.contact_name:
            user.nickname = payload.contact_name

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


def _own_order(db: Session, order_id: int, user: User) -> Order:
    """本人订单；他人/不存在一律 404，不泄露存在性。"""
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="订单不存在")
    return order


@router.get("/mine")
def list_my_orders(
    status: str | None = None,
    page: int | None = Query(default=None, ge=1),
    page_size: int | None = Query(default=None, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> OrdersOut:
    conds = [Order.user_id == user.id]
    if status and status != "all":
        if status == "ongoing":
            conds.append(Order.status.in_(["pending", "accepted"]))
        elif status in ("pending", "accepted", "done", "cancelled"):
            conds.append(Order.status == status)
        else:
            raise HTTPException(status_code=422, detail="不支持的状态筛选")
    total = db.scalar(select(func.count(Order.id)).where(*conds)) or 0
    stmt = select(Order).where(*conds).order_by(Order.created_at.desc(), Order.id.desc())
    # 兼容旧端：不传分页参数返回全部
    if page is not None or page_size is not None:
        ps = page_size or 20
        pg = page or 1
        stmt = stmt.offset((pg - 1) * ps).limit(ps)
    else:
        pg, ps = 1, total
    orders = db.scalars(stmt).all()
    return OrdersOut(items=[_order_out(db, order) for order in orders], total=total, page=pg, page_size=ps)


@router.get("/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> OrderOut:
    return _order_out(db, _own_order(db, order_id, user))


@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> OrderOut:
    order = _own_order(db, order_id, user)
    if order.status == "cancelled":
        return _order_out(db, order)  # 重复取消幂等
    if order.status != "pending":
        raise HTTPException(status_code=409, detail="订单已接单，无法自行取消，请联系站长")
    # 条件更新：与接单（管理端切片）并发时，只有仍是 pending 才能改为 cancelled
    from datetime import datetime as _dt
    result = db.execute(
        update(Order).where(Order.id == order.id, Order.status == "pending")
        .values(status="cancelled", cancelled_at=_dt.now())
    )
    if result.rowcount == 0:
        db.rollback()
        order = _own_order(db, order_id, user)  # 重读并发后的真实状态
        if order.status == "cancelled":
            return _order_out(db, order)
        raise HTTPException(status_code=409, detail="订单已接单，无法自行取消，请联系站长")
    db.commit()
    return _order_out(db, order)
