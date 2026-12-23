from fastapi import APIRouter, Depends
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import Settings, get_settings
from app.deps import require_admin
from app.models.entities import SiteSettings
from app.schemas import SiteIn, SiteOut

router = APIRouter()

_DEFAULTS = SiteOut(name="仓笑", hours="周一至周日 8:30–19:30", addr="青山区 建设一路 128 号", phone="")


def _tpl_fields(settings: Settings) -> dict:
    return {
        "wechat_tpl_accept": settings.wechat_tpl_accept or "",
        "wechat_tpl_reslot": settings.wechat_tpl_reslot or "",
        "wechat_tpl_done": settings.wechat_tpl_done or "",
    }


@router.get("")
def get_site(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> SiteOut:
    row = db.get(SiteSettings, 1)
    if row is None:  # 迁移未跑/行被删：给默认值，不 500
        return SiteOut(name=_DEFAULTS.name, hours=_DEFAULTS.hours, addr=_DEFAULTS.addr, phone=_DEFAULTS.phone, **_tpl_fields(settings))
    return SiteOut(name=row.name, hours=row.hours, addr=row.addr, phone=row.phone, **_tpl_fields(settings))


@router.put("", dependencies=[Depends(require_admin)])
def put_site(payload: SiteIn, db: Session = Depends(get_db)) -> SiteOut:
    if db.get(SiteSettings, 1) is None:
        db.add(SiteSettings(id=1))
        db.flush()
    # 无条件 UPDATE 全列：两并发 PUT 各改部分字段时（SQLAlchemy 只写脏字段）不会拼出混合行
    db.execute(
        update(SiteSettings)
        .where(SiteSettings.id == 1)
        .values(name=payload.name, hours=payload.hours, addr=payload.addr, phone=payload.phone)
    )
    db.commit()
    return SiteOut(name=payload.name, hours=payload.hours, addr=payload.addr, phone=payload.phone)
