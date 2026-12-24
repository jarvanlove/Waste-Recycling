import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.entities import Order, Settlement
from app.routers.orders import _order_out
from app.schemas import AdminOrdersOut, BoardOrderOut, BoardOut, OrderOut, SlotUpdateIn
from app.services import notify
from app.slots import canonical_slot, resolve_slot

router = APIRouter()


def _summary(items) -> str:
    """卡片摘要：估重去尾零（12.50→12.5kg），按件 ×N，顿号连接。"""
    parts = []
    for it in items:
        if it.pricing_type == "unit":
            unit = it.unit or "台"
            parts.append(f"{it.category_name} ×{it.quantity}{unit if unit != '台' else ''}")
        elif it.weight is None:
            parts.append(f"{it.category_name} 待称")
        else:
            weight = f"{it.weight:f}".rstrip("0").rstrip(".")
            parts.append(f"{it.category_name} {weight}kg")
    return "、".join(parts)


def _board_order(db: Session, order: Order) -> BoardOrderOut:
    out = _order_out(db, order)
    return BoardOrderOut(
        id=out.id,
        order_no=out.order_no,
        type=out.type,
        status=out.status,
        time_slot=out.time_slot,
        address=out.address,
        created_at=out.created_at,
        summary=_summary(out.items),
        total_estimated=out.total_estimated,
        settled_amount=out.settled_amount,
        settle_method=out.settle_method,
        settled_at=out.settled_at,
        items=out.items,
        slot_date=out.slot_date,
        verify_code=out.verify_code,
        contact_name=out.contact_name,
        contact_phone=out.contact_phone,
        remark=out.remark,
        accepted_at=out.accepted_at,
        done_at=out.done_at,
        cancelled_at=out.cancelled_at,
        discount_amount=out.discount_amount,
        estimate_pending=out.estimate_pending,
        settlement_id=out.settlement_id,
    )


@router.get("/board")
def board(db: Session = Depends(get_db)) -> BoardOut:
    today_start = datetime.combine(date.today(), time.min)
    settled = db.execute(
        select(Order, Settlement.amount)
        .join(Settlement, Settlement.order_id == Order.id)
        .where(Settlement.created_at >= today_start, Settlement.voided_at.is_(None))
        .order_by(Settlement.created_at.desc(), Settlement.id.desc())
    ).all()
    done_today: list[BoardOrderOut] = []
    seen: set[int] = set()
    for order, _amount in settled:
        if order.id in seen:
            continue
        seen.add(order.id)
        done_today.append(_board_order(db, order))
    live = db.scalars(
        select(Order)
        .where(Order.status.in_(["pending", "accepted"]))
        .order_by(Order.created_at.desc(), Order.id.desc())
    ).all()
    return BoardOut(
        pending=[_board_order(db, o) for o in live if o.status == "pending" and o.id not in seen],
        accepted=[_board_order(db, o) for o in live if o.status == "accepted" and o.id not in seen],
        done_today=done_today,
        today_settled_count=len(settled),
        today_settled_total=sum((amount for _, amount in settled), Decimal("0")).quantize(Decimal("0.01")),
    )


def _history_conditions(status: str | None, q: str | None, date_from: date | None, date_to: date | None) -> list:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")
    conds = []
    if status and status != "all":
        if status not in ("pending", "accepted", "done", "cancelled"):
            raise HTTPException(status_code=422, detail="不支持的状态筛选")
        conds.append(Order.status == status)
    if q and q.strip():
        conds.append(or_(
            Order.order_no.contains(q.strip(), autoescape=True),
            Order.contact_phone.contains(q.strip(), autoescape=True),
            Order.address.contains(q.strip(), autoescape=True),
        ))
    if date_from is not None:
        conds.append(Order.created_at >= datetime.combine(date_from, time.min))
    if date_to is not None and date_to != date.max:
        conds.append(Order.created_at < datetime.combine(date_to + timedelta(days=1), time.min))
    return conds


@router.get("")
def list_history_orders(
    status: str | None = None,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> AdminOrdersOut:
    """历史订单全量查询：状态/关键字（电话、单号、地址）/起止日期筛选 + SQL 分页下推。"""
    conds = _history_conditions(status, q, date_from, date_to)
    total = db.scalar(select(func.count(Order.id)).where(*conds)) or 0
    rows = db.scalars(
        select(Order).where(*conds)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return AdminOrdersOut(items=[_board_order(db, o) for o in rows], total=total, page=page, page_size=page_size)


_CSV_MAX_ROWS = 5000
_STATUS_CN = {"pending": "待接单", "accepted": "已接单", "done": "已完成", "cancelled": "已取消"}
_METHOD_CN = {"cash": "现金", "wechat_transfer": "微信转账", "credit": "赊账挂账"}


def _csv_cell(value) -> str:
    text = "" if value is None else str(value)
    # 防 Excel/表格软件把用户输入当公式执行（= / + / - / @ 开头）
    if text.lstrip()[:1] in ("=", "+", "-", "@"):
        return "'" + text
    return text


@router.get("/export.csv")
def export_history_csv(
    status: str | None = None,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> Response:
    """历史订单导出 CSV（UTF-8 BOM，Excel 双击不乱码）；与列表同筛选口径，上限 5000 行防内存放大。
    必须声明在 /{order_id} 之前，避免被路径参数当 int 解析成 422。"""
    conds = _history_conditions(status, q, date_from, date_to)
    rows = db.scalars(
        select(Order).where(*conds)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(_CSV_MAX_ROWS)
    ).all()
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([
        "单号", "创建时间", "方式", "状态", "客户姓名", "联系电话", "地址",
        "预约日期", "预约时段", "明细摘要", "预估金额", "实付金额", "抹零优惠",
        "结算方式", "备注", "核销码",
    ])
    for order in rows:
        out = _board_order(db, order)
        writer.writerow([_csv_cell(v) for v in (
            out.order_no,
            out.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "上门收" if out.type == "pickup" else "送到站",
            _STATUS_CN.get(out.status, out.status),
            out.contact_name, out.contact_phone, out.address,
            out.slot_date, out.time_slot, out.summary,
            f"{out.total_estimated:.2f}",
            f"{out.settled_amount:.2f}" if out.settled_amount is not None else "",
            f"{Decimal(out.discount_amount):.2f}" if out.discount_amount else "",
            _METHOD_CN.get(out.settle_method or "", out.settle_method or ""),
            out.remark, out.verify_code,
        )])
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="orders-export.csv"'},
    )


@router.get("/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db)) -> BoardOrderOut:
    """结算台预载用单查（不限状态）。"""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    return _board_order(db, order)


def _transition(
    db: Session, order_id: int, from_status: str, to_status: str, conflict_msg: str,
    extra_values: dict | None = None,
) -> OrderOut:
    """条件更新防并发：只有仍是期望前态才迁移，否则 409（与小程序取消对称）。"""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status != from_status:
        raise HTTPException(status_code=409, detail=conflict_msg)
    values = {"status": to_status, **(extra_values or {})}
    result = db.execute(
        update(Order).where(Order.id == order_id, Order.status == from_status).values(**values)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail=conflict_msg)
    db.commit()
    return _order_out(db, db.get(Order, order_id))


@router.post("/{order_id}/accept")
def accept_order(order_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> OrderOut:
    out = _transition(
        db, order_id, "pending", "accepted", "订单已取消或已完结，无法接单",
        extra_values={"accepted_at": datetime.now()},
    )
    notify.send_order_event(db, order_id, "accept", settings=settings)
    return out


@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> OrderOut:
    """spec L74：现场拒收发生在接单后，pending 与 accepted 都可取消。"""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status not in ("pending", "accepted"):
        raise HTTPException(status_code=409, detail="订单已完结，无法取消")
    result = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(["pending", "accepted"]))
        .values(status="cancelled", cancelled_at=datetime.now())
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="订单已完结，无法取消")
    db.commit()
    out = _order_out(db, db.get(Order, order_id))
    notify.send_order_event(db, order_id, "cancel", settings=settings)
    return out


@router.put("/{order_id}/slot")
def update_slot(order_id: int, payload: SlotUpdateIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> OrderOut:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status not in ("pending", "accepted"):
        raise HTTPException(status_code=409, detail="订单已完结，无法改时间")
    time_input = payload.time_slot
    if time_input is None and payload.slot_date is not None:
        time_input = canonical_slot(order.time_slot) or order.time_slot
    stored_slot, stored_date = resolve_slot(time_input, payload.slot_date)
    result = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(["pending", "accepted"]))
        .values(time_slot=stored_slot, slot_date=stored_date)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="订单已完结，无法改时间")
    db.commit()
    out = _order_out(db, db.get(Order, order_id))
    notify.send_order_event(db, order_id, "reslot", dedup_key=f"{stored_date or ''}|{stored_slot}", settings=settings)
    return out
