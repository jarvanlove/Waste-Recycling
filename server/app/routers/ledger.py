from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Order, Sale, Settlement
from app.routers.admin_orders import _summary
from app.routers.orders import _order_out
from app.schemas import LedgerOut, LedgerRow, WeekPoint

router = APIRouter()

_WEEK_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _settlement_memo(db: Session, order: Order) -> str:
    """收货付款摘要：明细摘要 + 地址头（上门单）或「到店散客」；客户信息不进摘要。"""
    head = _summary(_order_out(db, order).items)
    if order.address:
        return f"{head} · {order.address.split('·')[0].strip()}"
    return f"到店散客 · {head}"


@router.get("")
def ledger(db: Session = Depends(get_db)) -> LedgerOut:
    today = date.today()
    today_start = datetime.combine(today, time.min)
    month_start = datetime.combine(today.replace(day=1), time.min)
    week_start = datetime.combine(today - timedelta(days=today.isoweekday() - 1), time.min)

    settlements = db.execute(
        select(Settlement, Order)
        .join(Order, Order.id == Settlement.order_id)
        .where(Settlement.created_at >= min(week_start, month_start))
        .order_by(Settlement.created_at.desc(), Settlement.id.desc())
    ).all()
    sales = db.scalars(
        select(Sale)
        .where(Sale.created_at >= min(week_start, month_start))
        .order_by(Sale.created_at.desc(), Sale.id.desc())
    ).all()

    # 流水行：近 100 条按时间倒序（同刻按 id 稳定次序）
    rows = [
        LedgerRow(
            created_at=s.created_at, kind="expense",
            memo=_settlement_memo(db, order),
            amount=s.amount, method=s.method,
        )
        for s, order in settlements
    ] + [
        LedgerRow(created_at=sale.created_at, kind="income", memo=sale.memo, amount=sale.amount, method=sale.method)
        for sale in sales
    ]
    rows.sort(key=lambda r: r.created_at, reverse=True)
    rows = rows[:100]

    # 汇总：今日支出/收入 + 本月净额（自然月，收入−支出可为负）
    today_expense = sum((s.amount for s, _ in settlements if s.created_at >= today_start), Decimal("0"))
    today_income = sum((s.amount for s in sales if s.created_at >= today_start), Decimal("0"))
    month_expense = sum((s.amount for s, _ in settlements if s.created_at >= month_start), Decimal("0"))
    month_income = sum((s.amount for s in sales if s.created_at >= month_start), Decimal("0"))

    # 本周序列：ISO 周一至今
    week: list[WeekPoint] = []
    for i in range(today.isoweekday()):
        day_start = week_start + timedelta(days=i)
        day_end = day_start + timedelta(days=1)
        label = "今天" if day_start.date() == today else _WEEK_LABELS[i]
        week.append(WeekPoint(
            label=label,
            expense=sum((s.amount for s, _ in settlements if day_start <= s.created_at < day_end), Decimal("0")).quantize(Decimal("0.01")),
            income=sum((s.amount for s in sales if day_start <= s.created_at < day_end), Decimal("0")).quantize(Decimal("0.01")),
        ))

    return LedgerOut(
        today_expense=today_expense.quantize(Decimal("0.01")),
        today_income=today_income.quantize(Decimal("0.01")),
        month_net=(month_income - month_expense).quantize(Decimal("0.01")),
        rows=rows,
        week=week,
    )
