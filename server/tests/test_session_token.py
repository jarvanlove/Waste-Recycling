"""会话凭证（0.14.0，V2 加固）：HMAC-SHA256 签名 token 纯函数层。

钉死：签发往返 / 伪造签名 / 篡改 payload / 过期边界 / 异密钥 / 畸形 token 全形态。
now/ttl 可注入——过期用例不依赖 sleep。
"""
from app.session_token import issue_token, verify_token

SECRET = "s" * 32
OTHER = "x" * 32


def test_issue_verify_roundtrip():
    token = issue_token("openid-甲", SECRET, now=1000)
    assert verify_token(token, SECRET, now=1000) == "openid-甲"
    # TTL 边界内（7 天默认）
    assert verify_token(token, SECRET, now=1000 + 7 * 24 * 3600 - 1) == "openid-甲"


def test_forged_signature_rejected():
    token = issue_token("openid-1", SECRET, now=1000)
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    assert verify_token(tampered, SECRET, now=1001) is None


def test_tampered_payload_rejected():
    """改 payload 中 openid 不重签 → 验签失败。"""
    import base64
    import json

    token = issue_token("openid-alice", SECRET, now=1000)
    body, sig = token.rsplit(".", 1)
    _, payload_b64 = body.split(".", 1)
    payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)))
    payload["sub"] = "openid-eve"
    forged_body = "v1." + base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    forged = forged_body + "." + sig
    assert verify_token(forged, SECRET, now=1001) is None


def test_expired_token_rejected():
    token = issue_token("openid-1", SECRET, now=1000, ttl=100)
    assert verify_token(token, SECRET, now=1099) == "openid-1"
    assert verify_token(token, SECRET, now=1100) is None, "恰在 exp 必须判过期"


def test_wrong_secret_rejected():
    token = issue_token("openid-1", SECRET, now=1000)
    assert verify_token(token, OTHER, now=1001) is None


def test_malformed_tokens_rejected():
    for bad in ["", "v1", "v1.abc", "v2.abc.def", "not-base64!!!.def", "v1.aGVsbG8.def"]:
        assert verify_token(bad, SECRET, now=1001) is None, f"畸形 token 必须安全拒绝: {bad!r}"
    # payload 非 JSON / 缺字段 / 类型错
    import base64

    def _mk(payload_bytes: bytes) -> str:
        body = "v1." + base64.urlsafe_b64encode(payload_bytes).rstrip(b"=").decode("ascii")
        import hashlib
        import hmac

        sig = base64.urlsafe_b64encode(
            hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode("ascii")
        return body + "." + sig

    assert verify_token(_mk(b"not json"), SECRET, now=1001) is None
    assert verify_token(_mk(b'{"sub":"","exp":99999}'), SECRET, now=1001) is None, "空 openid 拒绝"
    assert verify_token(_mk(b'{"sub":123,"exp":99999}'), SECRET, now=1001) is None, "非串 openid 拒绝"
    assert verify_token(_mk(b'{"sub":"a"}'), SECRET, now=1001) is None, "缺 exp 拒绝"
    assert verify_token(_mk(b'{"sub":"a","exp":"soon"}'), SECRET, now=1001) is None, "非整 exp 拒绝"
