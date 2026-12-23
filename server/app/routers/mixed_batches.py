"""混装统货一口价收购与拆包分拣（0.25.0）。

- 收购不套 weight×unit_price 重算：OrderItem.amount 存精确一口价原价，Settlement.amount 存实付（原价-抹零）
- 拆包行锁 mixed_batches，校验有效重量叶子且非混装暂存，写暂存 out + 各品类 in 保持库存守恒；
  尾差 ≤0.5kg 允许 close_remaining 损耗完结（损耗部分也写暂存 out，暂存不留幽灵库存）
"""
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constants import MIXED_STAGING_NAME
from app.database import get_db
from app.models.entities import (
    Category,
    InventoryFlow,
    MixedBatch,
    MixedBatchItem,
    MixedBatchSort,
    Order,
    OrderItem,
    Settlement,
)
from app.routers.settlements import _is_key_conflict, _replay_by_key
from app.schemas import (
    MixedBatchCreateIn,
    MixedBatchListOut,
    MixedBatchOut,
    MixedSortIn,
    MixedSortRecordOut,
)
from app.services.credits import add_debit

router = APIRouter()


def _staging_category(db: Session) -> Category:
    cat = db.scalar(select(Category).where(
        Category.name == MIXED_STAGING_NAME, Category.parent_id.isnot(None),
    ))
    if cat is None:
        raise HTTPException(status_code=422, detail="未找到系统内置品类「混装暂存」，请先执行数据库迁移")
    return cat


def _batch_out(db: Session, batch: MixedBatch) -> MixedBatchOut:
    order = None
    if batch.settlement_id is not None:
        st = db.get(Settlement, batch.settlement_id)
        if st is not None and st.order_id is not None:
            order = db.get(Order, st.order_id)
    item_rows = db.execute(
        select(MixedBatchItem, Category.name)
        .join(Category, Category.id == MixedBatchItem.category_id)
        .where(MixedBatchItem.batch_id == batch.id)
        .order_by(MixedBatchItem.id.asc())
    ).all()
    items = [
        MixedSortRecordOut(
            category_id=it.category_id, category_name=cname, weight=it.weight, created_at=it.created_at,
        )
        for it, cname in item_rows
    ]
    sorted_sum = sum((it.weight for it in items), Decimal("0")).quantize(Decimal("0.01"))
    loss = (Decimal(batch.total_weight) - Decimal(batch.remaining_weight) - sorted_sum).quantize(Decimal("0.01"))
    return MixedBatchOut(
        id=batch.id, batch_no=batch.batch_no,
        order_id=order.id if order else None,
        gross_amount=batch.gross_amount, discount_amount=batch.discount_amount, amount=batch.amount,
        method=batch.method, total_weight=batch.total_weight, remaining_weight=batch.remaining_weight,
        sorted_weight=sorted_sum, loss_weight=max(loss, Decimal("0")), status=batch.status,
        contact_name=order.contact_name if order else "",
        contact_phone=(order.contact_phone if order else "") or "",
        memo=batch.memo, created_at=batch.created_at, items=items,
    )


def _replay_batch_by_key(db: Session, key: str) -> MixedBatchOut | None:
    replay = _replay_by_key(db, key)
    if replay is None:
        return None
    batch = db.scalar(select(MixedBatch).where(MixedBatch.settlement_id == db.scalar(
        select(Settlement.id).where(Settlement.idempotency_key == key)
    )))
    return _batch_out(db, batch) if batch is not None else None


@router.get("")
def list_mixed_batches(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> MixedBatchListOut:
    conds = []
    if status in ("open", "closed"):
        conds.append(MixedBatch.status == status)
    elif status is not None and status != "all":
        raise HTTPException(status_code=422, detail="不支持的批次状态筛选")
    total = db.scalar(select(func.count(MixedBatch.id)).where(*conds)) or 0
    open_count = db.scalar(select(func.count(MixedBatch.id)).where(MixedBatch.status == "open")) or 0
    batches = db.scalars(
        select(MixedBatch).where(*conds)
        .order_by(MixedBatch.created_at.desc(), MixedBatch.id.desc()).limit(200)
    ).all()
    return MixedBatchListOut(items=[_batch_out(db, b) for b in batches], total=total, open_count=open_count)


@router.post("")
def create_mixed_batch(payload: MixedBatchCreateIn, db: Session = Depends(get_db)) -> MixedBatchOut:
    if payload.idempotency_key:
        replay = _replay_batch_by_key(db, payload.idempotency_key)
        if replay is not None:
            return replay
    discount = (payload.discount_amount or Decimal("0")).quantize(Decimal("0.01"))
    if discount > payload.gross_amount:
        raise HTTPException(status_code=422, detail="抹零/优惠金额不能超过一口价金额")
    gross = payload.gross_amount.quantize(Decimal("0.01"))
    total = (gross - discount).quantize(Decimal("0.01"))
    if payload.method == "credit" and not payload.contact_phone:
        raise HTTPException(status_code=422, detail="赊账挂账需要填写客户手机号以便归集欠款")

    staging = _staging_category(db)
    now = datetime.now()
    today = now.date()
    order = Order(
        type="walkin", status="done", user_id=None,
        contact_name=payload.contact_name or "", contact_phone=payload.contact_phone or "",
        done_at=now, remark=payload.memo or "混装一口价",
    )
    db.add(order)
    db.flush()
    order.order_no = f"R{today:%Y%m%d}-{order.id:04d}"

    settlement = Settlement(
        order_id=order.id, method=payload.method, amount=total,
        gross_amount=gross, discount_amount=discount,
        remark=payload.memo or f"混装一口价 ¥{gross:.2f}（{payload.total_weight:.2f}kg）",
        idempotency_key=payload.idempotency_key,
    )
    db.add(settlement)
    try:
        db.flush()
        batch = MixedBatch(
            batch_no="TMP", gross_amount=gross, discount_amount=discount, amount=total,
            method=payload.method, total_weight=payload.total_weight,
            remaining_weight=payload.total_weight, status="open",
            settlement_id=settlement.id, memo=payload.memo,
        )
        db.add(batch)
        db.flush()
        batch.batch_no = f"MB{today:%Y%m%d}-{batch.id:04d}"
        ref_price = (gross / payload.total_weight).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        db.add(OrderItem(
            order_id=order.id, category_id=staging.id, pricing_type="weight",
            weight=payload.total_weight, quantity=None, unit_price=ref_price, amount=gross,
        ))
        db.add(InventoryFlow(
            category_id=staging.id, direction="in", weight=payload.total_weight, quantity=None,
            settlement_id=settlement.id, mixed_batch_id=batch.id,
            note=f"{batch.batch_no} 混装一口价入库",
        ))
        if payload.method == "credit":
            customer_key = f"p:{payload.contact_phone}"
            add_debit(
                db, user_id=None, customer_key=customer_key,
                customer_name=payload.contact_name or "", phone=payload.contact_phone or "",
                amount=total, settlement_id=settlement.id,
                memo=payload.memo or f"{batch.batch_no} 混装一口价赊账挂账",
            )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if not payload.idempotency_key or not _is_key_conflict(exc):
            raise
        winner = _replay_batch_by_key(db, payload.idempotency_key)
        if winner is None:
            raise
        return winner
    return _batch_out(db, batch)


@router.post("/{batch_id}/sort")
def sort_mixed_batch(batch_id: int, payload: MixedSortIn, db: Session = Depends(get_db)) -> MixedBatchOut:
    if payload.idempotency_key:
        existing = db.scalar(select(MixedBatchSort).where(
            MixedBatchSort.idempotency_key == payload.idempotency_key
        ))
        if existing is not None:
            if existing.batch_id != batch_id:
                raise HTTPException(status_code=409, detail="幂等键已被其他批次使用")
            batch = db.get(MixedBatch, batch_id)
            return _batch_out(db, batch)

    batch = db.scalar(select(MixedBatch).where(MixedBatch.id == batch_id).with_for_update())
    if batch is None:
        raise HTTPException(status_code=404, detail="混装批次不存在")
    if batch.status != "open":
        raise HTTPException(status_code=409, detail="该批次已完结分拣，不能继续拆包")

    merged: dict[int, Decimal] = {}
    for item in payload.items:
        merged[item.category_id] = merged.get(item.category_id, Decimal("0")) + item.weight

    cats: dict[int, Category] = {}
    for cid in merged:
        cat = db.get(Category, cid)
        if cat is None or cat.parent_id is None:
            raise HTTPException(status_code=422, detail=f"品类不存在或不是叶子品类: {cid}")
        if cat.name == MIXED_STAGING_NAME:
            raise HTTPException(status_code=422, detail="不能拆回「混装暂存」品类本身")
        if cat.pricing_type != "weight":
            raise HTTPException(status_code=422, detail=f"品类「{cat.name}」按件计价，混装拆包请选按重计价品类")
        cats[cid] = cat

    sorted_sum = sum(merged.values(), Decimal("0")).quantize(Decimal("0.01"))
    remaining = Decimal(batch.remaining_weight).quantize(Decimal("0.01"))
    if sorted_sum > remaining:
        raise HTTPException(status_code=422, detail=f"拆出重量超过批次剩余可拆重量（剩余 {remaining:.2f}kg）")

    new_remaining = remaining - sorted_sum
    loss = Decimal("0.00")
    if payload.close_remaining and new_remaining > 0:
        if new_remaining > Decimal("0.50"):
            raise HTTPException(status_code=422, detail="尾差超过 0.5kg，不可按损耗完结，请继续分拣")
        loss = new_remaining

    staging = _staging_category(db)
    note_suffix = f"（含尾差损耗 {loss:.2f}kg）" if loss > 0 else ""
    db.add(InventoryFlow(
        category_id=staging.id, direction="out", weight=sorted_sum + loss, quantity=None,
        mixed_batch_id=batch.id, note=f"{batch.batch_no} 拆包出库{note_suffix}",
    ))
    for cid, w in merged.items():
        db.add(MixedBatchItem(batch_id=batch.id, category_id=cid, weight=w))
        db.add(InventoryFlow(
            category_id=cid, direction="in", weight=w, quantity=None,
            mixed_batch_id=batch.id, note=f"{batch.batch_no} 拆包分拣入库",
        ))
    db.add(MixedBatchSort(
        batch_id=batch.id, idempotency_key=payload.idempotency_key,
        sorted_weight=sorted_sum, loss_weight=loss,
    ))
    batch.remaining_weight = Decimal("0.00") if payload.close_remaining else new_remaining
    if loss > 0:
        batch.memo = f"{batch.memo + ' · ' if batch.memo else ''}尾差 {loss:.2f}kg 按分拣损耗完结"
    if Decimal(batch.remaining_weight) == Decimal("0.00"):
        batch.status = "closed"
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if payload.idempotency_key and getattr(exc.orig, "sqlstate", None) == "23505":
            winner = db.scalar(select(MixedBatchSort).where(
                MixedBatchSort.idempotency_key == payload.idempotency_key
            ))
            if winner is not None and winner.batch_id == batch_id:
                return _batch_out(db, db.get(MixedBatch, batch_id))
        raise
    return _batch_out(db, batch)
