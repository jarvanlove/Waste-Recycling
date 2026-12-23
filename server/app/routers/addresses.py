import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.constants import PHONE_SEARCH_RE
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Address, User
from app.schemas import AddressIn, AddressOut, AddressesOut

router = APIRouter()

_MAX_ADDRESSES = 10


def _split_contact(payload: AddressIn) -> tuple[str, str, str]:
    """兼容旧 contact 单字段与新 contact_name/phone 分字段，返回 (contact, contact_name, phone)。"""
    raw = (payload.contact or "").strip()
    phone = payload.phone or ""
    name = (payload.contact_name or "").strip()
    if not phone and raw:
        m = PHONE_SEARCH_RE.search(raw)
        if m:
            phone = m.group(0)
    if not name and raw:
        remainder = PHONE_SEARCH_RE.sub("", raw) if not phone or phone in raw else raw
        name = re.sub(r"[\s·]+", " ", remainder).strip(" ·")
    contact = raw if raw else " ".join(x for x in (name, phone) if x).strip()
    return contact, name, phone


def _out(a: Address) -> AddressOut:
    return AddressOut(
        id=a.id, tag=a.tag, text=a.text, contact=a.contact,
        contact_name=a.contact_name or "", phone=a.phone or "",
    )


@router.get("")
def list_addresses(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AddressesOut:
    rows = db.scalars(
        select(Address).where(Address.user_id == user.id).order_by(Address.created_at, Address.id)
    ).all()
    return AddressesOut(items=[_out(a) for a in rows])


@router.post("")
def create_address(payload: AddressIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AddressOut:
    # 同一用户的计数+插入按用户行锁串行，防并发双双通过上限检查（9→11）
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    count = len(db.scalars(select(Address.id).where(Address.user_id == user.id)).all())
    if count >= _MAX_ADDRESSES:
        raise HTTPException(status_code=422, detail=f"地址最多保存 {_MAX_ADDRESSES} 条，请先删除不用的")
    contact, cname, phone = _split_contact(payload)
    address = Address(user_id=user.id, tag=payload.tag, text=payload.text, contact=contact,
                      contact_name=cname, phone=phone)
    db.add(address)
    db.commit()
    db.refresh(address)
    return _out(address)


@router.put("/{address_id}")
def update_address(
    address_id: int, payload: AddressIn,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
) -> AddressOut:
    address = db.get(Address, address_id)
    if address is None or address.user_id != user.id:
        raise HTTPException(status_code=404, detail="地址不存在")
    contact, cname, phone = _split_contact(payload)
    address.tag = payload.tag
    address.text = payload.text
    address.contact = contact
    address.contact_name = cname
    address.phone = phone
    db.commit()
    return _out(address)


@router.delete("/{address_id}")
def delete_address(address_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """本人地址才删得掉；他人/不存在一律 404，不泄露存在性。"""
    address = db.get(Address, address_id)
    if address is None or address.user_id != user.id:
        raise HTTPException(status_code=404, detail="地址不存在")
    db.execute(delete(Address).where(Address.id == address_id, Address.user_id == user.id))
    db.commit()
    return {"ok": True}
