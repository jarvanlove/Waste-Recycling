"""LLM 供应商目录（0.13.0）：key/base_url 走 .env，模型清单走官方 /v1/models。

- 不写死可选模型：管理端经 GET /api/admin/llm/models 实时拉官方列表给用户选
- DEFAULT_MODEL 仅作官方接口不可达且未手动指定时的兜底（单一来源，易更新）
- 留空模型名 + llm_auto_refresh=true → 按官方列表首位取「最新」（约定俗成 newest-first；
  不准时用户可在设置页手动指定，手动指定永远优先）
"""
import time

import httpx

PROVIDERS = {
    # default_model 为官方接口不可达且未手动指定时的兜底；经 /models 实测 MiniMax 列表 newest-first
    # （2026-12-09 实测：M2 已下线，最新为 MiniMax-M4）。会过期 → 靠 auto_refresh/设置页手动指定兜住
    "minimax": {"key": "minimax_api_key", "base": "minimax_base_url", "default_model": "MiniMax-M4"},
    # deepseek-chat 已于 2026-07-24 官方停用（对抗审查 F2）；2026-12-09 实测清单含 deepseek-flash
    "deepseek": {"key": "deepseek_api_key", "base": "deepseek_base_url", "default_model": "deepseek-flash"},
}
DEFAULT_MODEL = {name: spec["default_model"] for name, spec in PROVIDERS.items()}
EXCLUDE_KEYWORDS = ("embedding", "moderation", "tts", "voice")

_CHAT_MODEL_CACHE: dict[str, tuple[float, list[str]]] = {}
CACHE_TTL_SECONDS = 86400  # 官方模型清单按日缓存，避免每次问答都打 /models


class ProviderError(Exception):
    """供应商接口不可达或返回异常（调用方映射 502）。"""


def creds(provider: str, settings) -> tuple[str, str] | None:
    """返回 (api_key, base_url)；未配置 key 返回 None（调用方跳过该供应商）。"""
    spec = PROVIDERS[provider]
    key = getattr(settings, spec["key"], "")
    base = getattr(settings, spec["base"], "")
    if not key or not base:
        return None
    return key, base.rstrip("/")


def fetch_chat_models(provider: str, settings, timeout: float = 8.0, refresh: bool = False) -> list[str]:
    """GET {base}/models（OpenAI 兼容），返回 chat 模型 id 列表（缓存 24h，refresh=True 旁路）。

    未配置 key → ValueError（调用方映射 503）；网络错/非 2xx/响应结构异常 → ProviderError（502）。
    """
    got = creds(provider, settings)
    if got is None:
        label = {"minimax": "MiniMax", "deepseek": "DeepSeek"}.get(provider, provider)
        raise ValueError(f"未配置 {label} 的 AI 密钥")
    key, base = got
    cached = _CHAT_MODEL_CACHE.get(provider)
    if not refresh and cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    try:
        resp = httpx.get(
            f"{base}/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        # 结构校验（对抗审查 F10）：形状异常视为上游故障而非 500
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("models 响应结构异常")
        ids = []
        for item in payload["data"]:
            if not isinstance(item, dict):
                continue
            mid = item.get("id")
            if isinstance(mid, str) and mid and not any(k in mid.lower() for k in EXCLUDE_KEYWORDS):
                ids.append(mid)
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise ProviderError(f"{provider} 模型列表获取失败") from exc
    _CHAT_MODEL_CACHE[provider] = (time.time(), ids)
    return ids


def resolve_model(provider: str, configured: str, auto_refresh: bool, settings) -> str:
    """模型名决策：手动指定 > 自动拉最新（auto_refresh）> 静态兜底。"""
    if configured:
        return configured
    if auto_refresh:
        try:
            models = fetch_chat_models(provider, settings)
        except Exception:
            pass  # 官方接口任何异常都落静态兜底，问答链路不因取模型而断
        else:
            if models:
                return models[0]
    return DEFAULT_MODEL[provider]
