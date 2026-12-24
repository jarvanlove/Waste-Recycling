"""赊账欠款接口（0.25.0）：管理端欠款列表/明细/记还款 + 小程序本人欠款查询。"""
import csv
import io
from datetime import datetime, time
from decimal import Decimal
from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import CreditRecord, User
from app.schemas import (
    CreditCustomerOut,
    CreditDetailOut,
    CreditListOut,
    CreditRecordOut,
    CreditRepayIn,
)
from app.routers.ledger import _csv_safe
from app.services.credits import add_debit, customer_balance, perform_repay, signed_amount_case

__all__ = ["admin_router", "user_router", "add_debit", "customer_balance"]

admin_router = APIRouter()
user_router = APIRouter()


def _detail_out(db: Session, customer_key: str) -> CreditDetailOut:
    recs = db.scalars(
        select(CreditRecord).where(
            CreditRecord.customer_key == customer_key, CreditRecord.voided_at.is_(None)
        )
        .order_by(CreditRecord.created_at.asc(), CreditRecord.id.asc())
    ).all()
    running = 0
    out_recs: list[CreditRecordOut] = []
    last_name, last_phone = "", ""
    for r in recs:
        running += r.amount if r.kind == "debit" else -r.amount
        if r.customer_name:
            last_name = r.customer_name
        if r.phone:
            last_phone = r.phone
        out_recs.append(CreditRecordOut(
            id=r.id, kind=r.kind, amount=r.amount, balance_after=running,
            memo=r.memo, settlement_id=r.settlement_id, created_at=r.created_at,
        ))
    return CreditDetailOut(
        customer_key=customer_key, customer_name=last_name, phone=last_phone,
        balance=customer_balance(db, customer_key), records=out_recs,
    )


@admin_router.get("")
def list_credits(db: Session = Depends(get_db)) -> CreditListOut:
    # 纯流水 SUM 聚合出每个客户净余额，只取仍欠余额 > 0 的客户
    sum_expr = func.sum(signed_amount_case())
    keys_q = select(
        CreditRecord.customer_key.label("customer_key"),
        sum_expr.label("balance"),
    ).where(CreditRecord.voided_at.is_(None)).group_by(CreditRecord.customer_key).having(sum_expr > 0).subquery()

    latest_sub = (
        select(CreditRecord)
        .distinct(CreditRecord.customer_key)
        .order_by(CreditRecord.customer_key, CreditRecord.created_at.desc(), CreditRecord.id.desc())
        .subquery()
    )
    last_debit_sub = (
        select(
            CreditRecord.customer_key.label("k"),
            func.max(CreditRecord.created_at).label("last_debit_at"),
        )
        .where(CreditRecord.kind == "debit", CreditRecord.voided_at.is_(None))
        .group_by(CreditRecord.customer_key)
        .subquery()
    )
    rows = db.execute(
        select(
            keys_q.c.customer_key, keys_q.c.balance,
            latest_sub.c.customer_name, latest_sub.c.phone,
            last_debit_sub.c.last_debit_at,
        )
        .join(latest_sub, latest_sub.c.customer_key == keys_q.c.customer_key)
        .outerjoin(last_debit_sub, last_debit_sub.c.k == keys_q.c.customer_key)
        .order_by(keys_q.c.balance.desc(), last_debit_sub.c.last_debit_at.desc())
    ).all()
    items = [
        CreditCustomerOut(
            customer_key=r.customer_key, customer_name=r.customer_name or "",
            phone=r.phone or "", balance=r.balance, last_debit_at=r.last_debit_at,
        )
        for r in rows
    ]
    total = sum((i.balance for i in items), Decimal("0"))
    now = datetime.now()
    month_start = datetime.combine(now.date().replace(day=1), time.min)
    month_repaid = db.scalar(
        select(func.coalesce(func.sum(CreditRecord.amount), 0)).where(
            CreditRecord.kind == "credit", CreditRecord.voided_at.is_(None),
            CreditRecord.created_at >= month_start
        )
    ) or Decimal("0")
    return CreditListOut(
        items=items, total_balance=Decimal(total).quantize(Decimal("0.01")), customer_count=len(items),
        month_repaid=Decimal(month_repaid).quantize(Decimal("0.01")),
    )


@admin_router.get("/export.csv")
def export_credits_csv(db: Session = Depends(get_db)) -> Response:
    body = list_credits(db)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(["客户姓名", "联系电话", "当前欠款余额(元)", "最近挂账时间", "归集键"])
    for item in body.items:
        writer.writerow([
            _csv_safe(item.customer_name), _csv_safe(item.phone),
            f"{item.balance:.2f}",
            item.last_debit_at.strftime("%Y-%m-%d %H:%M:%S") if item.last_debit_at else "",
            _csv_safe(item.customer_key),
        ])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="credits.csv"'},
    )


@admin_router.get("/{customer_key}/records")
def credit_records(customer_key: str, db: Session = Depends(get_db)) -> CreditDetailOut:
    return _detail_out(db, customer_key)


@admin_router.post("/repay")
def repay_credit(payload: CreditRepayIn, db: Session = Depends(get_db)) -> CreditDetailOut:
    _rec, _balance = perform_repay(db, payload)
    return _detail_out(db, payload.customer_key)


@user_router.get("/mine")
def my_credits(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> CreditDetailOut:
    detail = _detail_out(db, f"u:{user.id}")
    if not detail.customer_name and user.nickname:
        detail.customer_name = user.nickname
    return detail
