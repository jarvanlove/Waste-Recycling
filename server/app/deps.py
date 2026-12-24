import hmac

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.entities import SiteSettings, User
from app.session_token import verify_token

ADMIN_SUBJECT = "admin"


def current_admin_pwd_ver(db: Session) -> int:
    row = db.get(SiteSettings, 1)
    return int(row.admin_pwd_ver) if row is not None and row.admin_pwd_ver is not None else 0


def _verify_admin_credential(token: str, settings: Settings, db: Session) -> bool:
    if not token:
        return False
    if settings.admin_token and hmac.compare_digest(token.encode("utf-8"), settings.admin_token.encode("utf-8")):
        return True
    if not settings.session_secret:
        return False
    subject = verify_token(token, settings.session_secret)
    if not subject:
        return False
    pwd_ver = current_admin_pwd_ver(db)
    if subject == ADMIN_SUBJECT:
        return pwd_ver == 0  # 0.27.0 之前的旧会话：仅在未改过密码时兼容
    if subject.startswith("admin:v"):
        try:
            return int(subject[7:]) == pwd_ver
        except ValueError:
            return False
    return False


def require_admin(
    x_admin_token: str = Header(default=""),
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """管理端双通道门禁：X-Admin-Token 静态令牌（verify 兼容）或密码登录签发的会话 token。

    会话 token 同时支持放在 X-Admin-Token 头（管理端前端沿用）或 Authorization: Bearer。
    """
    if not settings.admin_token and not settings.session_secret:
        raise HTTPException(status_code=503, detail="服务端未配置管理端准入（ADMIN_TOKEN / SESSION_SECRET）")
    token = x_admin_token
    if not token and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not _verify_admin_credential(token, settings, db):
        raise HTTPException(status_code=401, detail="未授权的管理端请求")


def get_current_user(
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """小程序用户：Authorization: Bearer <token> 识别（0.14.0 会话凭证加固，V2）。

    - token 以 mock- 开头：开发直连通道，mock_login_enabled=true 时免验签直通（V1 测试/验收零成本）
    - 其余 token：HMAC 验签 + 过期检查，未配置 session_secret → 503（不静默降级回裸 openid）
    - 空凭证 → 401；建档四件套原样保留
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="缺少会话凭证（Authorization: Bearer <token>）")
    # HTTP 认证方案名大小写不敏感（RFC 9110）：bearer/Bearer 等价，凭证字节原样保留
    scheme, _, cred = authorization.partition(" ")
    if scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="会话凭证格式错误")
    token = cred.strip()
    if not token:
        raise HTTPException(status_code=401, detail="缺少会话凭证（Authorization: Bearer <token>）")
    if token.startswith("mock-"):
        if not settings.mock_login_enabled:
            raise HTTPException(status_code=401, detail="mock 登录已关闭")
        openid = token
    else:
        if not settings.session_secret:
            raise HTTPException(status_code=503, detail="服务端未配置会话密钥（SESSION_SECRET）")
        openid = verify_token(token, settings.session_secret)
        if openid is None or openid == ADMIN_SUBJECT or openid.startswith("admin:"):
            # admin 会话主体不能当用户身份使用
            raise HTTPException(status_code=401, detail="会话凭证无效或已过期，请重新登录")
    user = db.scalar(select(User).where(User.openid == openid))
    if user is None:
        user = User(openid=openid)
        db.add(user)
        try:
            # 读请求也要把首访建档落库，否则生产上每次请求都重复插入
            db.commit()
        except IntegrityError:
            # 并发首访撞唯一约束：回滚后读对方已提交的行
            db.rollback()
            user = db.scalar(select(User).where(User.openid == openid))
    return user
