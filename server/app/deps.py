from fastapi import Depends, Header, HTTPException

from app.config import Settings, get_settings


def require_admin(
    x_admin_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> None:
    """管理端接口的最低门禁：X-Admin-Token 必须匹配服务端配置。"""
    if not settings.admin_token:
        raise HTTPException(status_code=503, detail="服务端未配置 ADMIN_TOKEN")
    if x_admin_token != settings.admin_token:
        raise HTTPException(status_code=401, detail="未授权的管理端请求")
