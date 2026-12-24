import csv
import io
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import case, func, literal, select, union_all
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Category, CreditRecord, Order, OrderItem, Sale, Settlement
from app.routers.admin_orders import _summary
from app.schemas import LedgerOut, LedgerRow, WeekPoint

router = APIRouter()

_WEEK_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
_EXPORT_LIMIT = 5000
_CSV_UNSAFE_START = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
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
            if not _PHONE_RUN.search(re.sub(r"[\s-]", "", addr_head)):
                return f"{head} · {addr_head}"
        return f"{head} · 上门收货"
    return f"到店散客 · {head}"


def _validate_range(date_from: date | None, date_to: date | None) -> None:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")


def _flow_union(date_from: date | None, date_to: date | None, kind: Literal["all", "expense", "income", "repay", "credit"]):
    """结算（支出）+ 卖货（收入）同构子查询 UNION ALL，排序/计数/分页全部下推 PostgreSQL。"""
    start = datetime.combine(date_from, time.min) if date_from is not None else None
    # date.max 加一天会 OverflowError；9999-12-31 已是最大可表示日期，无需上界
    end = (
        None
        if date_to is None or date_to == date.max
        else datetime.combine(date_to + timedelta(days=1), time.min)
    )
    parts = []
    if kind in ("all", "expense", "credit"):
        s_conds = [Settlement.voided_at.is_(None)]
        if kind == "credit":
            s_conds.append(Settlement.method == "credit")
        if start is not None:
            s_conds.append(Settlement.created_at >= start)
        if end is not None:
            s_conds.append(Settlement.created_at < end)
        parts.append(select(
            Settlement.id.label("ref_id"),
            Settlement.created_at.label("created_at"),
            literal("expense").label("kind"),
            Settlement.amount.label("amount"),
            Settlement.method.label("method"),
            literal(None, type_=Sale.memo.type).label("sale_memo"),
        ).where(*s_conds))
    if kind in ("all", "income"):
        i_conds = []
        if start is not None:
            i_conds.append(Sale.created_at >= start)
        if end is not None:
            i_conds.append(Sale.created_at < end)
        parts.append(select(
            Sale.id.label("ref_id"),
            Sale.created_at.label("created_at"),
            literal("income").label("kind"),
            Sale.amount.label("amount"),
            Sale.method.label("method"),
            Sale.memo.label("sale_memo"),
        ).where(*i_conds))
    if kind in ("all", "repay"):
        r_conds = [CreditRecord.kind == "credit"]
        if start is not None:
            r_conds.append(CreditRecord.created_at >= start)
        if end is not None:
            r_conds.append(CreditRecord.created_at < end)
        parts.append(select(
            CreditRecord.id.label("ref_id"),
            CreditRecord.created_at.label("created_at"),
            literal("repay").label("kind"),
            CreditRecord.amount.label("amount"),
            case(
                (CreditRecord.memo.like("%还款（现金）%"), literal("cash")),
                else_=literal("wechat_transfer"),
            ).label("method"),
            CreditRecord.memo.label("sale_memo"),
        ).where(*r_conds))
    return union_all(*parts).subquery()


def _hydrate_rows(db: Session, page_rows: list) -> list[LedgerRow]:
    """按当前页 ref_id 批量回填摘要（卖货摘要随 UNION 投影；仅结算单查明细与订单）。"""
    settle_ids = [r.ref_id for r in page_rows if r.kind == "expense"]
    settle_map: dict[int, tuple[Settlement, Order | None]] = {}
    items_by_order: dict[int, list] = {}
    if settle_ids:
        for s, order in db.execute(
            select(Settlement, Order)
            .outerjoin(Order, Order.id == Settlement.order_id)
            .where(Settlement.id.in_(settle_ids))
        ).all():
            settle_map[s.id] = (s, order)
        order_ids = [o.id for _, o in settle_map.values() if o is not None]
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

    rows: list[LedgerRow] = []
    for r in page_rows:
        if r.kind == "expense":
            pair = settle_map.get(r.ref_id)
            if pair is None:
                continue
            s, order = pair
            memo = _settlement_memo(s, order, items_by_order.get(order.id if order else -1, []))
        else:
            memo = r.sale_memo or ("还款销账" if r.kind == "repay" else "")
        rows.append(LedgerRow(
            created_at=r.created_at, kind=r.kind, memo=memo, amount=r.amount, method=r.method,
        ))
    return rows


def _daily_sums(db: Session, model, floor: datetime, upper: datetime) -> dict[date, Decimal]:
    day_col = func.date_trunc("day", model.created_at)
    return {
        day.date(): total
        for day, total in db.execute(
            select(day_col, func.coalesce(func.sum(model.amount), 0))
            .where(*([model.created_at >= floor, model.created_at < upper]
                     + ([model.voided_at.is_(None)] if model is Settlement else [])))
            .group_by(day_col)
        ).all()
    }


@router.get("")
def ledger(
    date_from: date | None = None,
    date_to: date | None = None,
    kind: Literal["all", "expense", "income", "repay", "credit"] = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> LedgerOut:
    _validate_range(date_from, date_to)
    today = date.today()
    today_start = datetime.combine(today, time.min)
    tomorrow_start = today_start + timedelta(days=1)
    month_start_date = today.replace(day=1)
    week_start = datetime.combine(today - timedelta(days=today.isoweekday() - 1), time.min)
    floor = min(week_start, today_start.replace(day=1))

    s_daily = _daily_sums(db, Settlement, floor, tomorrow_start)
    i_daily = _daily_sums(db, Sale, floor, tomorrow_start)
    today_expense = s_daily.get(today, Decimal("0"))
    today_income = i_daily.get(today, Decimal("0"))
    month_expense = sum((v for d, v in s_daily.items() if d >= month_start_date), Decimal("0"))
    month_income = sum((v for d, v in i_daily.items() if d >= month_start_date), Decimal("0"))

    week: list[WeekPoint] = []
    for i in range(today.isoweekday()):
        day_start = (week_start + timedelta(days=i)).date()
        label = "今天" if day_start == today else _WEEK_LABELS[i]
        week.append(WeekPoint(
            label=label,
            expense=s_daily.get(day_start, Decimal("0")).quantize(Decimal("0.01")),
            income=i_daily.get(day_start, Decimal("0")).quantize(Decimal("0.01")),
        ))

    union = _flow_union(date_from, date_to, kind)
    total = db.scalar(select(func.count()).select_from(union)) or 0
    page_rows = db.execute(
        select(union)
        .order_by(union.c.created_at.desc(), union.c.kind.asc(), union.c.ref_id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    rows = _hydrate_rows(db, page_rows)

    # 0.25.0 口径：已付（现金+微信）与赊账挂账拆开；还款销账独立统计不重复记支出
    paid_rows = db.execute(
        select(
            func.coalesce(func.sum(Settlement.amount).filter(Settlement.method != "credit"), 0),
            func.coalesce(func.sum(Settlement.amount).filter(
                (Settlement.method == "credit") & (Settlement.created_at >= today_start)
            ), 0),
            func.coalesce(func.sum(Settlement.amount).filter(Settlement.method == "credit"), 0),
        ).where(
            Settlement.voided_at.is_(None),
            Settlement.created_at >= datetime.combine(month_start_date, time.min),
        )
    ).one()
    month_repay = db.scalar(
        select(func.coalesce(func.sum(CreditRecord.amount), 0)).where(
            CreditRecord.kind == "credit", CreditRecord.created_at >= datetime.combine(month_start_date, time.min)
        )
    ) or Decimal("0")

    return LedgerOut(
        today_expense=today_expense.quantize(Decimal("0.01")),
        today_income=today_income.quantize(Decimal("0.01")),
        month_net=(month_income - month_expense).quantize(Decimal("0.01")),
        month_paid=Decimal(paid_rows[0]).quantize(Decimal("0.01")),
        today_credit=Decimal(paid_rows[1]).quantize(Decimal("0.01")),
        month_credit=Decimal(paid_rows[2]).quantize(Decimal("0.01")),
        month_repay=Decimal(month_repay).quantize(Decimal("0.01")),
        month_income=month_income.quantize(Decimal("0.01")),
        month_cash_net=(month_income - Decimal(paid_rows[0]) + Decimal(month_repay)).quantize(Decimal("0.01")),
        rows=rows,
        week=week,
        total=total,
        page=page,
        page_size=page_size,
    )


def _csv_safe(value: str) -> str:
    """防 Excel/WPS 公式注入：= + - @ 及制表/回车开头的单元格前置单引号。"""
    return f"'{value}" if value.startswith(_CSV_UNSAFE_START) else value


@router.get("/export.csv")
def export_ledger_csv(
    date_from: date | None = None,
    date_to: date | None = None,
    kind: Literal["all", "expense", "income", "repay", "credit"] = "all",
    db: Session = Depends(get_db),
) -> Response:
    """按当前筛选导出全量台账（上限 5000 行，忽略分页）；UTF-8 BOM 兼容 Excel 中文。"""
    _validate_range(date_from, date_to)
    union = _flow_union(date_from, date_to, kind)
    page_rows = db.execute(
        select(union)
        .order_by(union.c.created_at.desc(), union.c.kind.asc(), union.c.ref_id.desc())
        .limit(_EXPORT_LIMIT)
    ).all()
    rows = _hydrate_rows(db, page_rows)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(["时间", "类型", "摘要", "收入(元)", "支出(元)", "结算方式"])
    kind_text = {"expense": "收货付款", "income": "卖货收入", "repay": "还款销账"}
    method_text = {"cash": "现金", "wechat_transfer": "微信转账", "credit": "赊账挂账"}
    for row in rows:
        is_income = row.kind == "income"
        is_repay = row.kind == "repay"
        kind_label = "赊账收货（未付）" if row.kind == "expense" and row.method == "credit" else kind_text.get(row.kind, row.kind)
        memo_out = f"{row.memo}（¥{row.amount:.2f}）" if is_repay else row.memo
        writer.writerow([
            row.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            _csv_safe(kind_label),
            _csv_safe(memo_out),
            f"{row.amount:.2f}" if is_income else "",
            f"{row.amount:.2f}" if (not is_income and not is_repay) else "",
            _csv_safe(method_text.get(row.method, row.method)),
        ])
    filename = f"ledger_{datetime.now():%Y%m%d_%H%M%S}.csv"
    return Response(
        content="﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
