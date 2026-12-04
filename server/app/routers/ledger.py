from datetime import date, datetime, time, timedelta
from decimal import Decimal
import re
from types import SimpleNamespace

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Category, Order, OrderItem, Sale, Settlement
from app.routers.admin_orders import _summary
from app.schemas import LedgerOut, LedgerRow, WeekPoint

router = APIRouter()

_WEEK_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
_ROWS_LIMIT = 100


_PHONE_RUN = re.compile(r"\d{7,}")


def _settlement_memo(settlement: Settlement, order: Order | None, items) -> str:
    """收货付款摘要：明细摘要 + 地址头（上门单且地址按 · 分隔）/ 上门收货 / 到店散客。

    客户常在同一自由文本里填门牌+姓名+电话：只有存在 · 分隔时才取头段，
    否则回退为「上门收货」，姓名电话不进摘要。
    地址簿拼接保证有 · 后，头段仍可能混有整段联系信息（用户粘贴），
    含 ≥7 位连续数字（手机号量级）即回退「上门收货」。
    """
    if order is None or order.order_no is None:
        return "收货付款 · 无关联订单"
    head = _summary(items) if items else "收货"
    if order.address:
        if "·" in order.address:
            addr_head = order.address.split("·")[0].strip()
            if not _PHONE_RUN.search(addr_head):
                return f"{head} · {addr_head}"
        return f"{head} · 上门收货"
    return f"到店散客 · {head}"


@router.get("")
def ledger(db: Session = Depends(get_db)) -> LedgerOut:
    today = date.today()
    today_start = datetime.combine(today, time.min)
    month_start = datetime.combine(today.replace(day=1), time.min)
    week_start = datetime.combine(today - timedelta(days=today.isoweekday() - 1), time.min)
    floor = min(week_start, month_start)

    # 汇总窗口（周/月）数据：金额从结算/卖货记录直接聚合，与订单展示字段无关
    win_settlements = db.scalars(select(Settlement).where(Settlement.created_at >= floor)).all()
    win_sales = db.scalars(select(Sale).where(Sale.created_at >= floor)).all()

    today_expense = sum((s.amount for s in win_settlements if s.created_at >= today_start), Decimal("0"))
    today_income = sum((s.amount for s in win_sales if s.created_at >= today_start), Decimal("0"))
    month_expense = sum((s.amount for s in win_settlements if s.created_at >= month_start), Decimal("0"))
    month_income = sum((s.amount for s in win_sales if s.created_at >= month_start), Decimal("0"))

    week: list[WeekPoint] = []
    for i in range(today.isoweekday()):
        day_start = week_start + timedelta(days=i)
        day_end = day_start + timedelta(days=1)
        label = "今天" if day_start.date() == today else _WEEK_LABELS[i]
        week.append(WeekPoint(
            label=label,
            expense=sum((s.amount for s in win_settlements if day_start <= s.created_at < day_end), Decimal("0")).quantize(Decimal("0.01")),
            income=sum((s.amount for s in win_sales if day_start <= s.created_at < day_end), Decimal("0")).quantize(Decimal("0.01")),
        ))

    # 流水行：全历史各取最近 N 条合并裁 N（不受周/月窗口截断）
    settlements = db.execute(
        select(Settlement, Order)
        .outerjoin(Order, Order.id == Settlement.order_id)
        .order_by(Settlement.created_at.desc(), Settlement.id.desc())
        .limit(_ROWS_LIMIT)
    ).all()
    sales = db.scalars(
        select(Sale).order_by(Sale.created_at.desc(), Sale.id.desc()).limit(_ROWS_LIMIT)
    ).all()

    # 摘要所需的明细一次性批量取回（避免逐笔 N+1）
    order_ids = [order.id for _, order in settlements if order is not None]
    items_by_order: dict[int, list] = {}
    if order_ids:
        for item, category_name in db.execute(
            select(OrderItem, Category.name)
            .join(Category, Category.id == OrderItem.category_id)
            .where(OrderItem.order_id.in_(order_ids))
        ):
            items_by_order.setdefault(item.order_id, []).append(SimpleNamespace(
                category_name=category_name,
                pricing_type=item.pricing_type,
                weight=item.weight,
                quantity=item.quantity,
            ))

    rows = [
        LedgerRow(
            created_at=s.created_at, kind="expense",
            memo=_settlement_memo(s, order, items_by_order.get(order.id if order else -1, [])),
            amount=s.amount, method=s.method,
        )
        for s, order in settlements
    ] + [
        LedgerRow(created_at=sale.created_at, kind="income", memo=sale.memo, amount=sale.amount, method=sale.method)
        for sale in sales
    ]
    rows.sort(key=lambda r: r.created_at, reverse=True)
    rows = rows[:_ROWS_LIMIT]

    return LedgerOut(
        today_expense=today_expense.quantize(Decimal("0.01")),
        today_income=today_income.quantize(Decimal("0.01")),
        month_net=(month_income - month_expense).quantize(Decimal("0.01")),
        rows=rows,
        week=week,
    )
