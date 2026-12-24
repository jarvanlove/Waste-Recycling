"""赊账欠款领域服务（纯流水 SUM 聚合余额，还款咨询锁防并发超还）。"""
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import CreditRecord

_REPAY_METHOD_LABEL = {"cash": "现金", "wechat_transfer": "微信转账"}


def signed_amount_case():
    return case((CreditRecord.kind == "debit", CreditRecord.amount), else_=-CreditRecord.amount)


def customer_balance(db: Session, customer_key: str) -> Decimal:
    val = db.scalar(select(func.coalesce(func.sum(signed_amount_case()), 0)).where(
        CreditRecord.customer_key == customer_key, CreditRecord.voided_at.is_(None)
    ))
    return Decimal(val).quantize(Decimal("0.01"))


def add_debit(db: Session, *, user_id: int | None, customer_key: str, customer_name: str,
              phone: str, amount: Decimal, settlement_id: int, memo: str) -> None:
    db.add(CreditRecord(
        user_id=user_id, customer_key=customer_key, customer_name=customer_name or "",
        phone=phone or "", kind="debit", amount=amount, settlement_id=settlement_id, memo=memo,
    ))


def replay_repay(db: Session, key: str | None, customer_key: str) -> CreditRecord | None:
    if not key:
        return None
    return db.scalar(select(CreditRecord).where(
        CreditRecord.idempotency_key == key, CreditRecord.kind == "credit",
    ))


def perform_repay(db: Session, payload) -> tuple[CreditRecord, Decimal]:
    """幂等重放 → 咨询锁串行同客户还款 → 校验余额 → 写 credit 流水。失败抛 HTTPException。"""
    existing = replay_repay(db, payload.idempotency_key, payload.customer_key)
    if existing is not None:
        return existing, customer_balance(db, existing.customer_key)

    # 同一 customer_key 的并发还款串行化，杜绝两个请求同时读到同一余额而超还
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(payload.customer_key, 0))))
    existing = replay_repay(db, payload.idempotency_key, payload.customer_key)
    if existing is not None:
        return existing, customer_balance(db, existing.customer_key)

    last = db.scalar(
        select(CreditRecord).where(CreditRecord.customer_key == payload.customer_key)
        .order_by(CreditRecord.id.desc()).limit(1)
    )
    if last is None:
        raise HTTPException(status_code=404, detail="未找到该欠款客户")
    balance = customer_balance(db, payload.customer_key)
    if balance <= 0:
        raise HTTPException(status_code=422, detail="该客户当前无欠款余额")
    if payload.amount > balance:
        raise HTTPException(status_code=422, detail=f"还款金额超过当前欠款（当前欠款 ¥{balance:.2f}）")

    method_label = _REPAY_METHOD_LABEL[payload.method]
    memo = f"{last.customer_name or '欠款客户'} 还款（{method_label}）"
    if payload.memo:
        memo = f"{memo} · {payload.memo}"
    rec = CreditRecord(
        user_id=last.user_id, customer_key=last.customer_key,
        customer_name=last.customer_name, phone=last.phone,
        kind="credit", amount=payload.amount, settlement_id=None,
        memo=memo, idempotency_key=payload.idempotency_key,
    )
    db.add(rec)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if payload.idempotency_key:
            winner = replay_repay(db, payload.idempotency_key, payload.customer_key)
            if winner is not None:
                return winner, customer_balance(db, winner.customer_key)
        raise
    db.refresh(rec)
    return rec, customer_balance(db, rec.customer_key)
