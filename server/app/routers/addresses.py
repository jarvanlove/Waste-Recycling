from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Address, User
from app.schemas import AddressIn, AddressOut, AddressesOut

router = APIRouter()

_MAX_ADDRESSES = 10


@router.get("")
def list_addresses(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AddressesOut:
    rows = db.scalars(
        select(Address).where(Address.user_id == user.id).order_by(Address.created_at, Address.id)
    ).all()
    return AddressesOut(items=[AddressOut(id=a.id, tag=a.tag, text=a.text, contact=a.contact) for a in rows])


@router.post("")
def create_address(payload: AddressIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AddressOut:
    # 同一用户的计数+插入按用户行锁串行，防并发双双通过上限检查（9→11）
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    count = len(db.scalars(select(Address.id).where(Address.user_id == user.id)).all())
    if count >= _MAX_ADDRESSES:
        raise HTTPException(status_code=422, detail=f"地址最多保存 {_MAX_ADDRESSES} 条，请先删除不用的")
    address = Address(user_id=user.id, tag=payload.tag, text=payload.text, contact=payload.contact)
    db.add(address)
    db.commit()
    db.refresh(address)
    return AddressOut(id=address.id, tag=address.tag, text=address.text, contact=address.contact)


@router.delete("/{address_id}")
def delete_address(address_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """本人地址才删得掉；他人/不存在一律 404，不泄露存在性。"""
    address = db.get(Address, address_id)
    if address is None or address.user_id != user.id:
        raise HTTPException(status_code=404, detail="地址不存在")
    db.execute(delete(Address).where(Address.id == address_id, Address.user_id == user.id))
    db.commit()
    return {"ok": True}
