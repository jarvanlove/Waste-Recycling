from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.entities import (
    Category,
    CreditRecord,
    InventoryFlow,
    Order,
    MixedBatch,
    OrderItem,
    PriceItem,
    Settlement,
)
from app.routers.prices import _latest_price_list
from app.schemas import SettlementCreateIn, SettlementOut, SettlementVoidIn, SettlementVoidOut, TodaySettlementOut
from app.services.credits import customer_balance
from app.services import notify

router = APIRouter()


def _replay_by_key(db: Session, key: str) -> SettlementOut | None:
    """按幂等键查已落库结算并重放其回执；未命中返回 None。"""
    existing = db.scalar(select(Settlement).where(Settlement.idempotency_key == key))
    if existing is None:
        return None
    existing_order = db.get(Order, existing.order_id)
    return SettlementOut(
        id=existing.id, order_id=existing_order.id, order_no=existing_order.order_no,
        amount=existing.amount, method=existing.method,
        gross_amount=existing.gross_amount, discount_amount=existing.discount_amount,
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
def create_settlement(payload: SettlementCreateIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> SettlementOut:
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
    gross = sum((amount for *_, amount in prepared), Decimal("0")).quantize(Decimal("0.01"))
    if gross > Decimal("99999999.99"):
        raise HTTPException(status_code=422, detail="合计金额超出可受理范围，请核对明细")
    discount = (payload.discount_amount or Decimal("0")).quantize(Decimal("0.01"))
    if discount > gross:
        raise HTTPException(status_code=422, detail="抹零/优惠金额不能超过明细合计")
    total = (gross - discount).quantize(Decimal("0.01"))

    contact_phone = payload.contact_phone or (order.contact_phone if order else "") or ""
    contact_name = payload.contact_name or (order.contact_name if order else "") or ""
    if payload.method == "credit" and not contact_phone:
        raise HTTPException(status_code=422, detail="赊账挂账需要填写客户手机号以便归集欠款")

    now = datetime.now()
    if order is None:
        # 到店散客：一单到底，无状态流转（spec）；记录联系人与完成时间便于赊账归集
        order = Order(
            type="walkin", status="done", user_id=None,
            contact_name=contact_name, contact_phone=contact_phone,
            done_at=now, remark=payload.remark or "",
        )
        db.add(order)
        db.flush()
        order.order_no = f"R{today:%Y%m%d}-{order.id:04d}"
    else:
        # 上门单完成：实际称重明细整体替换预估明细，并写完成时间戳
        db.execute(delete(OrderItem).where(OrderItem.order_id == order.id))
        values = {"status": "done", "done_at": now}
        if contact_phone and not order.contact_phone:
            values["contact_phone"] = contact_phone
        if contact_name and not order.contact_name:
            values["contact_name"] = contact_name
        result = db.execute(
            update(Order).where(Order.id == order.id, Order.status == "accepted").values(**values)
        )
        if result.rowcount == 0:
            db.rollback()
            # 并发兜底：winner 的条件更新抢先提交（先查 key 再 409）
            if payload.idempotency_key:
                replay = _replay_by_key(db, payload.idempotency_key)
                if replay is not None:
                    return replay
            raise HTTPException(status_code=409, detail="只有已接单的订单才能称重结算")
        order.contact_phone = contact_phone
        order.contact_name = contact_name

    settlement = Settlement(
        order_id=order.id, method=payload.method, amount=total,
        gross_amount=gross, discount_amount=discount, remark=payload.remark,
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
        if payload.method == "credit":
            # 与结算同事务写入挂账流水：结算幂等键唯一性天然保证挂账不重复（幂等键冲突整事务回滚）
            customer_key = f"u:{order.user_id}" if order.user_id else f"p:{contact_phone}"
            db.add(CreditRecord(
                user_id=order.user_id, customer_key=customer_key,
                customer_name=contact_name, phone=contact_phone,
                kind="debit", amount=total, settlement_id=settlement.id,
                memo=payload.remark or f"{order.order_no} 赊账挂账",
            ))
        settlement_id = settlement.id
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
    done_order_id = order.id  # commit 后实例属性过期，先取定主键
    notify.send_order_event(db, done_order_id, "done", settings=settings)
    return SettlementOut(
        id=settlement_id, order_id=order.id, order_no=order.order_no, amount=total, method=payload.method,
        gross_amount=gross, discount_amount=discount,
    )


@router.post("/{settlement_id}/void")
def void_settlement(
    settlement_id: int,
    payload: SettlementVoidIn,
    db: Session = Depends(get_db),
) -> SettlementVoidOut:
    """结算红冲：原单留痕作废，回冲库存入库流水、剔除台账支出口径，联动欠款与预约单状态。"""
    s = db.scalar(select(Settlement).where(Settlement.id == settlement_id).with_for_update())
    if s is None:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if s.voided_at is not None:
        raise HTTPException(status_code=422, detail="该笔结算已红冲，请勿重复操作")

    batch_id = db.scalar(select(MixedBatch.id).where(MixedBatch.settlement_id == s.id))
    if batch_id is not None:
        raise HTTPException(status_code=422, detail="混装批次单请在「库存」页按批次核对处理，不支持直接红冲")

    now = datetime.now()
    if s.method == "credit":
        debit_rec = db.scalar(
            select(CreditRecord).where(
                CreditRecord.settlement_id == s.id,
                CreditRecord.kind == "debit",
                CreditRecord.voided_at.is_(None),
            ).with_for_update()
        )
        if debit_rec is not None:
            # 与客户还款共用同一把咨询锁，杜绝并发还款与红冲把余额冲成负数
            db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(debit_rec.customer_key, 0))))
            # 先算后改：当前余额减去本笔挂账若会成负（说明已被还款部分冲抵），直接拒绝
            new_balance = customer_balance(db, debit_rec.customer_key) - Decimal(debit_rec.amount)
            if new_balance < Decimal("0"):
                raise HTTPException(
                    status_code=422,
                    detail="该笔挂账已部分被还款冲抵，直接冲销会产生负欠款，请先核对往来账",
                )
            debit_rec.voided_at = now

    in_flows = db.scalars(
        select(InventoryFlow).where(InventoryFlow.settlement_id == s.id, InventoryFlow.direction == "in")
    ).all()
    for flow in in_flows:
        db.add(InventoryFlow(
            category_id=flow.category_id, direction="out",
            weight=flow.weight, quantity=flow.quantity,
            settlement_id=s.id, note=f"红冲作废 #{s.id}（{payload.reason}）",
        ))

    s.voided_at = now
    s.void_reason = payload.reason

    order = db.get(Order, s.order_id) if s.order_id is not None else None
    if order is not None and order.type in ("pickup", "dropoff"):
        order.status = "accepted"
        order.done_at = None
    elif order is not None and order.type == "walkin":
        order.status = "cancelled"
        order.cancelled_at = now

    db.commit()
    return SettlementVoidOut(
        settlement_id=settlement_id, voided_at=now,
        order_id=order.id if order else 0,
        order_status=order.status if order else "",
        amount=s.amount,
    )


@router.get("/today")
def today_summary(db: Session = Depends(get_db)) -> TodaySettlementOut:
    today_start = datetime.combine(date.today(), time.min)
    count, total = db.execute(
        select(func.count(Settlement.id), func.coalesce(func.sum(Settlement.amount), 0))
        .where(
            Settlement.voided_at.is_(None),
            Settlement.created_at >= today_start,
            Settlement.created_at < today_start + timedelta(days=1),
        )
    ).one()
    return TodaySettlementOut(count=count, total=Decimal(total).quantize(Decimal("0.01")))
