import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.session_token import issue_token

router = APIRouter()

# 进程内失败限流：同一客户端 IP 60 秒内最多失败 10 次
_WINDOW_SECONDS = 60
_MAX_FAILURES = 10
_login_failures: dict[str, list[float]] = {}


def _client_ip(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown"


def _is_limited(ip: str, now: float) -> bool:
    history = [t for t in _login_failures.get(ip, []) if now - t < _WINDOW_SECONDS]
    _login_failures[ip] = history
    return len(history) >= _MAX_FAILURES


def _record_failure(ip: str, now: float) -> None:
    _login_failures.setdefault(ip, []).append(now)


class AdminLoginIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class AdminLoginOut(BaseModel):
    token: str
    expires_in: int
    token_type: str = "bearer"


@router.post("/login", response_model=AdminLoginOut)
def admin_login(payload: AdminLoginIn, request: Request, settings: Settings = Depends(get_settings)):
    now = time.time()
    ip = _client_ip(request)
    if _is_limited(ip, now):
        raise HTTPException(status_code=429, detail="尝试次数过多，请 1 分钟后再试")

    expected = settings.admin_password or settings.admin_token
    if not expected:
        raise HTTPException(status_code=503, detail="服务端未配置管理端密码（ADMIN_PASSWORD）")
    if not settings.session_secret or not settings.session_secret.strip():
        raise HTTPException(status_code=503, detail="服务端未配置会话密钥（SESSION_SECRET）")
    if settings.admin_session_ttl_seconds <= 0:
        raise HTTPException(status_code=503, detail="管理端会话时长配置异常")

    if not hmac.compare_digest(payload.password.encode("utf-8"), expected.encode("utf-8")):
        _record_failure(ip, now)
        raise HTTPException(status_code=401, detail="密码错误，请重新输入")

    token = issue_token("admin", settings.session_secret, ttl=settings.admin_session_ttl_seconds)
    return AdminLoginOut(token=token, expires_in=settings.admin_session_ttl_seconds)


@router.post("/logout")
def admin_logout() -> dict:
    """无状态 HMAC 会话：前端丢弃 token 即退出；全量吊销通过轮换 SESSION_SECRET 完成。"""
    return {"ok": True}
