"""小程序订阅消息额度上报（0.25.0）：用户 tap 授权后上报 accept 结果累加可用额度。"""
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import PushSubscription, User
from app.schemas import NotifySubscribeIn

router = APIRouter()


@router.post("/subscribe")
def report_subscribe(
    payload: NotifySubscribeIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    allowed = {
        t for t in (settings.wechat_tpl_accept, settings.wechat_tpl_reslot, settings.wechat_tpl_done) if t
    }
    for tpl_id, result in payload.results.items():
        # 只累加服务端已启用模板的 accept 授权，拒绝/封禁/未知模板不记账
        if result != "accept" or tpl_id not in allowed:
            continue
        stmt = pg_insert(PushSubscription.__table__).values(
            user_id=user.id, template_id=tpl_id, quota=1,
        ).on_conflict_do_update(
            constraint="uq_push_sub_user_tpl",
            set_={"quota": PushSubscription.quota + 1, "updated_at": func.now()},
        )
        db.execute(stmt)
    db.commit()
    return {"ok": True}
