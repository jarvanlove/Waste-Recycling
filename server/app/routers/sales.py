from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Sale
from app.schemas import SaleCreateIn, SaleOut

router = APIRouter()


@router.post("")
def create_sale(payload: SaleCreateIn, db: Session = Depends(get_db)) -> SaleOut:
    """卖货登记：卖给下游的收入（金额+摘要+方式，一单到底）。"""
    sale = Sale(amount=payload.amount, memo=payload.memo, method=payload.method)
    db.add(sale)
    db.commit()
    db.refresh(sale)
    return SaleOut(
        id=sale.id,
        amount=sale.amount,
        memo=sale.memo,
        method=sale.method,
        created_at=sale.created_at,
    )
