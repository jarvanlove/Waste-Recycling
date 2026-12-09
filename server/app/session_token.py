"""会话凭证（V2/0.14.0）：无状态 HMAC-SHA256 签名 token，纯 stdlib 零新增依赖。

token = "v1." + b64url(payload_json) + "." + b64url(HMAC_SHA256(secret, "v1." + payload_b64))
payload = {"sub": openid, "iat": 签发时秒, "exp": 过期时秒}

- 无表无清理作业；吊销 = 轮换 SESSION_SECRET（DEPLOYMENT.md 已文档化）
- verify_token 对伪造/篡改/过期/畸形一律返回 None（不抛异常），调用方统一 401
- now/ttl 可注入：过期用例不依赖 sleep
"""
import base64
import hashlib
import hmac
import json
import time

TOKEN_TTL_SECONDS = 7 * 24 * 3600  # 微信 session_key 惯例 7 天
_PREFIX = "v1."


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def issue_token(openid: str, secret: str, now: int | None = None, ttl: int = TOKEN_TTL_SECONDS) -> str:
    """签发会话 token。secret 必须非空（调用方在配置缺失时先返 503，不签弱凭证）。"""
    issued_at = int(time.time()) if now is None else now
    payload = json.dumps(
        {"sub": openid, "iat": issued_at, "exp": issued_at + ttl},
        separators=(",", ":"),
    ).encode("utf-8")
    body = _PREFIX + _b64url(payload)
    sig = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return body + "." + _b64url(sig)


def verify_token(token: str, secret: str, now: int | None = None) -> str | None:
    """验签并解出 openid；伪造/篡改/过期/畸形一律 None。不抛异常。"""
    try:
        body, sig = token.rsplit(".", 1)
        if not body.startswith(_PREFIX):
            return None
        expected = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64url_decode(sig)):
            return None
        payload = json.loads(_b64url_decode(body[len(_PREFIX):]))
        openid = payload["sub"]
        if not isinstance(openid, str) or not openid:
            return None
        exp = payload["exp"]
        if not isinstance(exp, int):
            return None
        current = int(time.time()) if now is None else now
        if current >= exp:
            return None
        return openid
    except Exception:
        return None
