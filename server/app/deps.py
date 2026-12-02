from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.entities import User


def require_admin(
    x_admin_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> None:
    """管理端接口的最低门禁：X-Admin-Token 必须匹配服务端配置。"""
    if not settings.admin_token:
        raise HTTPException(status_code=503, detail="服务端未配置 ADMIN_TOKEN")
    if x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="未授权的管理端请求")


def get_current_user(
    x_openid: str = Header(default=""),
    db: Session = Depends(get_db),
) -> User:
    """小程序用户：X-Openid（mock 登录）识别，首次访问自动建档；空 openid 一律 401。"""
    if not x_openid:
        raise HTTPException(status_code=401, detail="缺少用户标识（X-Openid）")
    user = db.scalar(select(User).where(User.openid == x_openid))
    if user is None:
        user = User(openid=x_openid)
        db.add(user)
        try:
            # 读请求也要把首访建档落库，否则生产上每次请求都重复插入
            db.commit()
        except IntegrityError:
            # 并发首访撞唯一约束：回滚后读对方已提交的行
            db.rollback()
            user = db.scalar(select(User).where(User.openid == x_openid))
    return user
