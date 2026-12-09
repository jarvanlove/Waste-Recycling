"""真实微信登录（0.13.0）：POST /api/auth/login 为纯凭证交换端点。

- 未配置 WECHAT_APPID/WECHAT_SECRET → 503；微信 errcode 40029/45011 → 422；其余 errcode/网络错 → 502
- 成功只回 {openid}：session_key 不落库、不进响应、不写日志（日志只记 errcode）
- 端点零写库副作用：首访建档仍由 get_current_user 惰性完成（复用其并发安全逻辑）
- _exchange 独立成函数便于 monkeypatch 注入假传输
"""
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings, get_settings

router = APIRouter()

_CODE2SESSION_URL = "https://api.weixin.qq.com/sns/jscode2session"
# 凭证类错误（无效/已用/频率限制）：客户端可重试或重新拉起 wx.login
_RETRYABLE_ERRCODES = {40029, 40163, 45011}


class LoginIn(BaseModel):
    code: str = Field(min_length=1, max_length=128)


class LoginOut(BaseModel):
    openid: str


def _exchange(appid: str, secret: str, code: str) -> dict:
    """调微信 code2session；网络错/超时/非 2xx 直接抛 httpx.HTTPError（调用方映射 502）。"""
    resp = httpx.get(
        _CODE2SESSION_URL,
        params={
            "appid": appid,
            "secret": secret,
            "js_code": code,
            "grant_type": "authorization_code",
        },
        timeout=8.0,
    )
    resp.raise_for_status()
    return resp.json()


@router.post("/login")
def login(payload: LoginIn, settings: Settings = Depends(get_settings)) -> LoginOut:
    if not settings.wechat_appid or not settings.wechat_secret:
        raise HTTPException(503, "服务端未配置微信凭据（WECHAT_APPID/WECHAT_SECRET）")
    try:
        data = _exchange(settings.wechat_appid, settings.wechat_secret, payload.code)
    except (httpx.HTTPError, ValueError) as exc:  # ValueError: 微信回了非 JSON
        raise HTTPException(502, "微信登录接口不可达") from exc
    # 结构校验（对抗审查 F10）：非对象/异常形状视为上游故障 502，不裸抛 500
    if not isinstance(data, dict):
        raise HTTPException(502, "微信登录响应格式异常")
    errcode = data.get("errcode", 0)
    if errcode:
        logging.warning("wechat code2session errcode=%s", errcode)  # 只记 errcode，不记 code/密钥
        if errcode in _RETRYABLE_ERRCODES:
            raise HTTPException(422, f"登录凭证无效或已过期（{data.get('errmsg', 'wechat error')}），请重试")
        raise HTTPException(502, f"微信登录失败（errcode={errcode}）")
    openid = data.get("openid")
    if not isinstance(openid, str) or not openid:
        raise HTTPException(502, "微信登录响应缺少 openid")
    return LoginOut(openid=openid)
