from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.entities import User
from app.session_token import verify_token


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
        if openid is None:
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
