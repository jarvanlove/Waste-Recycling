from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.models.entities import SiteSettings
from app.schemas import SiteIn, SiteOut

router = APIRouter()

_DEFAULTS = SiteOut(name="青山回收站", hours="周一至周日 8:30–19:30", addr="青山区 建设一路 128 号", phone="")


@router.get("")
def get_site(db: Session = Depends(get_db)) -> SiteOut:
    row = db.get(SiteSettings, 1)
    if row is None:  # 迁移未跑/行被删：给默认值，不 500
        return _DEFAULTS
    return SiteOut(name=row.name, hours=row.hours, addr=row.addr, phone=row.phone)


@router.put("", dependencies=[Depends(require_admin)])
def put_site(payload: SiteIn, db: Session = Depends(get_db)) -> SiteOut:
    row = db.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
    row.name = payload.name
    row.hours = payload.hours
    row.addr = payload.addr
    row.phone = payload.phone
    db.add(row)
    db.commit()
    return SiteOut(name=row.name, hours=row.hours, addr=row.addr, phone=row.phone)
