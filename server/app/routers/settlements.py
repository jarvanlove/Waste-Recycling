from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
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


def _replay_by_key(db: Session, key: str) -> SettlementOut | None:
    """按幂等键查已落库结算并重放其回执；未命中返回 None。"""
    existing = db.scalar(select(Settlement).where(Settlement.idempotency_key == key))
    if existing is None:
        return None
    existing_order = db.get(Order, existing.order_id)
    return SettlementOut(
        order_id=existing_order.id, order_no=existing_order.order_no,
        amount=existing.amount, method=existing.method,
    )


def _is_key_conflict(exc: IntegrityError) -> bool:
    """仅当唯一键冲突命中幂等键约束时才允许重放兜底（其余完整性错误继续 500）。"""
    orig = exc.orig
    if getattr(orig, "sqlstate", None) != "23505":
        return False
    diag = getattr(orig, "diag", None)
    return getattr(diag, "constraint_name", None) == "uq_settlements_idempotency_key"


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
    if payload.idempotency_key:
        # 幂等重放优先于一切校验：网络重试拿到的是原成功结果，而非订单状态 409
        replay = _replay_by_key(db, payload.idempotency_key)
        if replay is not None:
            return replay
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
            # 并发兜底：winner 可能在本请求 key 预查之后才提交（先查 key 再 409）
            if payload.idempotency_key:
                replay = _replay_by_key(db, payload.idempotency_key)
                if replay is not None:
                    return replay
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
            # 并发兜底：winner 的条件更新抢先提交（先查 key 再 409）
            if payload.idempotency_key:
                replay = _replay_by_key(db, payload.idempotency_key)
                if replay is not None:
                    return replay
            raise HTTPException(status_code=409, detail="只有已接单的订单才能称重结算")

    settlement = Settlement(
        order_id=order.id, method=payload.method, amount=total,
        idempotency_key=payload.idempotency_key,
    )
    db.add(settlement)
    try:
        db.flush()  # 拿 settlement.id；key 唯一冲突也在此抛出并进入重放兜底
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
    except IntegrityError as exc:
        # 并发插入竞争兜底：另一请求已用同 key 落库，重放其结果；其余完整性错误继续上抛 500
        db.rollback()
        if not payload.idempotency_key or not _is_key_conflict(exc):
            raise
        winner_replay = _replay_by_key(db, payload.idempotency_key)
        if winner_replay is None:
            raise
        return winner_replay
    return SettlementOut(order_id=order.id, order_no=order.order_no, amount=total, method=payload.method)


@router.get("/today")
def today_summary(db: Session = Depends(get_db)) -> TodaySettlementOut:
    today_start = datetime.combine(date.today(), time.min)
    count, total = db.execute(
        select(func.count(Settlement.id), func.coalesce(func.sum(Settlement.amount), 0))
        .where(Settlement.created_at >= today_start, Settlement.created_at < today_start + timedelta(days=1))
    ).one()
    return TodaySettlementOut(count=count, total=Decimal(total).quantize(Decimal("0.01")))
