import hashlib
import hmac
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.deps import current_admin_pwd_ver, require_admin
from app.models.entities import SiteSettings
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


class ChangePasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=64)


_PBKDF2_ITERATIONS = 200_000


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def _verify_password_hash(password: str, encoded: str) -> bool:
    try:
        algo, iters_s, salt, digest = encoded.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters_s)
        )
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, TypeError):
        return False


def _check_admin_password(db: Session, plain: str, settings: Settings) -> bool:
    row = db.get(SiteSettings, 1)
    if row is not None and row.admin_password_hash:
        return _verify_password_hash(plain, row.admin_password_hash)
    expected = settings.admin_password or settings.admin_token
    if not expected:
        return False
    return hmac.compare_digest(plain.encode("utf-8"), expected.encode("utf-8"))


@router.post("/login", response_model=AdminLoginOut)
def admin_login(
    payload: AdminLoginIn,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    now = time.time()
    ip = _client_ip(request)
    if _is_limited(ip, now):
        raise HTTPException(status_code=429, detail="尝试次数过多，请 1 分钟后再试")

    row = db.get(SiteSettings, 1)
    has_db_pwd = bool(row is not None and row.admin_password_hash)
    expected = settings.admin_password or settings.admin_token
    if not has_db_pwd and not expected:
        raise HTTPException(status_code=503, detail="服务端未配置管理端密码（ADMIN_PASSWORD）")
    if not settings.session_secret or not settings.session_secret.strip():
        raise HTTPException(status_code=503, detail="服务端未配置会话密钥（SESSION_SECRET）")
    if settings.admin_session_ttl_seconds <= 0:
        raise HTTPException(status_code=503, detail="管理端会话时长配置异常")

    if not _check_admin_password(db, payload.password, settings):
        _record_failure(ip, now)
        raise HTTPException(status_code=401, detail="密码错误，请重新输入")

    token = issue_token(f"admin:v{current_admin_pwd_ver(db)}", settings.session_secret, ttl=settings.admin_session_ttl_seconds)
    return AdminLoginOut(token=token, expires_in=settings.admin_session_ttl_seconds)


@router.post("/logout")
def admin_logout() -> dict:
    """无状态 HMAC 会话：前端丢弃 token 即退出；全量吊销通过轮换 SESSION_SECRET 完成。"""
    return {"ok": True}


@router.post("/change-password", dependencies=[Depends(require_admin)])
def change_password(
    payload: ChangePasswordIn,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    now = time.time()
    ip = _client_ip(request)
    if _is_limited(ip, now):
        raise HTTPException(status_code=429, detail="尝试次数过多，请 1 分钟后再试")
    if not _check_admin_password(db, payload.old_password, settings):
        _record_failure(ip, now)
        raise HTTPException(status_code=401, detail="原密码不正确")
    new_pwd = payload.new_password
    if not new_pwd.strip() or new_pwd != new_pwd.strip() or "\n" in new_pwd or "\r" in new_pwd:
        raise HTTPException(status_code=422, detail="新密码不能含首尾空格或换行")
    if new_pwd == payload.old_password:
        raise HTTPException(status_code=422, detail="新密码不能与当前密码相同")

    row = db.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
        db.add(row)
        db.flush()
    row.admin_password_hash = _hash_password(new_pwd)
    row.admin_pwd_ver = int(row.admin_pwd_ver or 0) + 1
    db.commit()
    return {"ok": True}
