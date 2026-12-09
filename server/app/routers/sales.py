from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Category, InventoryFlow, Sale
from app.schemas import SaleCreateIn, SaleOut

router = APIRouter()


def _balance(db: Session, category_id: int, pricing_type: str):
    """净结余 = SUM(direction=in) - SUM(direction=out)。单管理员低并发：同事务内 SUM 即可
    （与 inventory.py 读模型的 READ COMMITTED 取舍一致）。"""
    column = InventoryFlow.weight if pricing_type == "weight" else InventoryFlow.quantity
    return db.scalar(
        select(func.coalesce(func.sum(
            case((InventoryFlow.direction == "in", column), else_=-column)
        ), 0)).where(InventoryFlow.category_id == category_id)
    )


def _replay_by_key(db: Session, key: str) -> SaleOut | None:
    """0.15.0：按幂等键查已落库卖货并重放其回执；未命中返回 None。"""
    existing = db.scalar(select(Sale).where(Sale.idempotency_key == key))
    if existing is None:
        return None
    return SaleOut(
        id=existing.id,
        amount=existing.amount,
        memo=existing.memo,
        method=existing.method,
        created_at=existing.created_at,
    )


def _payload_matches(replay: SaleOut, payload: SaleCreateIn) -> bool:
    """0.15.0 修复轮：同键异参 = 另一笔卖货——重放前比对已存回执，不一致拒绝（409）。

    防止「响应丢失后站长改单重试」拿到旧回执却确认新金额（三镜 high 共识）。"""
    return (
        replay.amount == payload.amount
        and replay.memo == payload.memo
        and replay.method == payload.method
    )


def _is_key_conflict(exc: IntegrityError) -> bool:
    """仅当唯一键冲突命中幂等键约束时才允许重放兜底（其余完整性错误继续 500）。"""
    orig = exc.orig
    if getattr(orig, "sqlstate", None) != "23505":
        return False
    diag = getattr(orig, "diag", None)
    return getattr(diag, "constraint_name", None) == "uq_sales_idempotency_key"


@router.post("")
def create_sale(payload: SaleCreateIn, db: Session = Depends(get_db)) -> SaleOut:
    """卖货登记：金额+摘要+方式；挂品类时同事务写出库流水（卖货即减库存，一笔两账）。

    0.15.0：idempotency_key 命中即重放原回执——网络重试/双击不得重复 Sale+出库双写。
    """
    if payload.idempotency_key:
        # 幂等重放优先于一切校验：重试拿到的是原成功结果，而非结余不足 422
        replay = _replay_by_key(db, payload.idempotency_key)
        if replay is not None:
            if not _payload_matches(replay, payload):
                raise HTTPException(status_code=409, detail="该幂等键已用于另一笔卖货（内容不一致），请更换幂等键")
            return replay
    category: Category | None = None
    if payload.category_id is not None:
        category = db.get(Category, payload.category_id)
        if category is None or category.parent_id is None:
            raise HTTPException(status_code=404, detail=f"品类不存在: {payload.category_id}")
        if category.pricing_type == "weight":
            if payload.weight is None or payload.quantity is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按重计价，请填写称重")
        else:
            if payload.quantity is None or payload.weight is not None:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」按件计价，请填写数量")
        balance = Decimal(_balance(db, category.id, category.pricing_type))
        if payload.idempotency_key:
            # 0.15.0 修复轮：并发窗口——首单可能在本请求查键与查结余之间提交；
            # 此时重试应拿回原成功结果，而非结余不足 422（settlements 409 复查同款）
            replay = _replay_by_key(db, payload.idempotency_key)
            if replay is not None:
                if not _payload_matches(replay, payload):
                    raise HTTPException(status_code=409, detail="该幂等键已用于另一笔卖货（内容不一致），请更换幂等键")
                return replay
        if category.pricing_type == "weight":
            if payload.weight > balance:
                raise HTTPException(status_code=422, detail=f"品类「{category.name}」结余不足（结余 {balance} kg）")
        elif payload.quantity > int(balance):
            raise HTTPException(status_code=422, detail=f"品类「{category.name}」结余不足（结余 {int(balance)} 台）")
    sale = Sale(
        amount=payload.amount,
        memo=payload.memo,
        method=payload.method,
        idempotency_key=payload.idempotency_key,
    )
    db.add(sale)
    try:
        db.flush()  # 先取 sale.id，供出库流水挂 sale_id 对账外键；必须在 try 内：
        # 并发同键时撞唯一约束发生在这里（0.15.0 修复轮，三镜 high），不得裸抛 500
        if category is not None:
            db.add(InventoryFlow(
                category_id=category.id,
                direction="out",
                weight=payload.weight,
                quantity=payload.quantity,
                settlement_id=None,
                sale_id=sale.id,  # 0.15.0：卖货出库对账外键
                note=f"卖货出库 · {payload.memo}",
            ))
        db.commit()
    except IntegrityError as exc:
        # 并发兜底：另一请求在本请求 key 预查之后才提交（先查 key 再撞唯一约束）
        if payload.idempotency_key and _is_key_conflict(exc):
            db.rollback()
            replay = _replay_by_key(db, payload.idempotency_key)
            if replay is not None:
                if not _payload_matches(replay, payload):
                    raise HTTPException(status_code=409, detail="该幂等键已用于另一笔卖货（内容不一致），请更换幂等键")
                return replay
        raise
    db.refresh(sale)
    return SaleOut(
        id=sale.id,
        amount=sale.amount,
        memo=sale.memo,
        method=sale.method,
        created_at=sale.created_at,
    )
