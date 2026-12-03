from datetime import date, datetime, time
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Order, Settlement
from app.routers.orders import _order_out
from app.schemas import BoardOrderOut, BoardOut, OrderOut, SlotUpdateIn

router = APIRouter()


def _summary(items) -> str:
    """卡片摘要：估重去尾零（12.50→12.5kg），按件 ×N，顿号连接。"""
    parts = []
    for it in items:
        if it.pricing_type == "unit":
            parts.append(f"{it.category_name} ×{it.quantity}")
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
        items=out.items,
    )


@router.get("/board")
def board(db: Session = Depends(get_db)) -> BoardOut:
    today_start = datetime.combine(date.today(), time.min)
    settled = db.execute(
        select(Order, Settlement.amount)
        .join(Settlement, Settlement.order_id == Order.id)
        .where(Settlement.created_at >= today_start)
        .order_by(Settlement.created_at.desc(), Settlement.id.desc())
    ).all()
    done_today: list[BoardOrderOut] = []
    seen: set[int] = set()
    for order, _amount in settled:
        if order.id in seen:
            continue
        seen.add(order.id)
        done_today.append(_board_order(db, order))
    # live 列排除今日已结算单：两次查询之间结算提交的竞态下同一单不得两列同现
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


@router.get("/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db)) -> BoardOrderOut:
    """结算台预载用单查（不限状态）。"""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    return _board_order(db, order)


def _transition(db: Session, order_id: int, from_status: str, to_status: str, conflict_msg: str) -> OrderOut:
    """条件更新防并发：只有仍是期望前态才迁移，否则 409（与小程序取消对称）。"""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status != from_status:
        raise HTTPException(status_code=409, detail=conflict_msg)
    result = db.execute(
        update(Order).where(Order.id == order_id, Order.status == from_status).values(status=to_status)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail=conflict_msg)
    db.commit()
    return _order_out(db, db.get(Order, order_id))


@router.post("/{order_id}/accept")
def accept_order(order_id: int, db: Session = Depends(get_db)) -> OrderOut:
    return _transition(db, order_id, "pending", "accepted", "订单已取消或已完结，无法接单")


@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, db: Session = Depends(get_db)) -> OrderOut:
    """spec L74：现场拒收发生在接单后，pending 与 accepted 都可取消。"""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status not in ("pending", "accepted"):
        raise HTTPException(status_code=409, detail="订单已完结，无法取消")
    result = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(["pending", "accepted"]))
        .values(status="cancelled")
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="订单已完结，无法取消")
    db.commit()
    return _order_out(db, db.get(Order, order_id))


@router.put("/{order_id}/slot")
def update_slot(order_id: int, payload: SlotUpdateIn, db: Session = Depends(get_db)) -> OrderOut:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status not in ("pending", "accepted"):
        raise HTTPException(status_code=409, detail="订单已完结，无法改时间")
    result = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.status.in_(["pending", "accepted"]))
        .values(time_slot=payload.time_slot)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="订单已完结，无法改时间")
    db.commit()
    return _order_out(db, db.get(Order, order_id))
