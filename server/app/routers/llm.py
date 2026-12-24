"""问一问引擎配置（0.13.0）：管理端读写 SiteSettings 的 LLM 四字段 + 官方模型列表代理。

- key 只走 .env（Settings），不落库、不进响应体，configured 只回布尔
- 独立端点而非扩展 /api/site：站点信息 PUT 是无条件全列覆写，两区块同端点会互踩；
  且 GET /api/site 公开无鉴权，不应携带引擎配置
- GET /models 代理官方 OpenAI 兼容 /v1/models，给设置页下拉供数
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.agent.providers import ProviderError, creds, fetch_chat_models
from app.config import Settings, get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import SiteSettings
from app.schemas import LlmSettingsIn, LlmSettingsOut

router = APIRouter()


def _configured(provider: str, settings: Settings) -> bool:
    return creds(provider, settings) is not None


@router.get("/settings")
def get_llm_settings(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
) -> LlmSettingsOut:
    row = db.get(SiteSettings, 1)
    return LlmSettingsOut(
        llm_provider=row.llm_provider if row else "minimax",
        llm_primary_model=row.llm_primary_model if row else "",
        llm_backup_model=row.llm_backup_model if row else "",
        llm_auto_refresh=row.llm_auto_refresh if row else False,
        minimax_configured=_configured("minimax", settings),
        deepseek_configured=_configured("deepseek", settings),
    )


@router.put("/settings")
def put_llm_settings(
    payload: LlmSettingsIn,
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
) -> LlmSettingsOut:
    if payload.llm_provider != "rule" and not _configured(payload.llm_provider, settings):
        label = {"minimax": "MiniMax", "deepseek": "DeepSeek"}.get(payload.llm_provider, payload.llm_provider)
        raise HTTPException(422, f"未配置 {label} 的 AI 密钥，请在服务器环境变量中配置")
    if db.get(SiteSettings, 1) is None:
        db.add(SiteSettings(id=1))
        db.flush()
    db.execute(
        update(SiteSettings)
        .where(SiteSettings.id == 1)
        .values(
            llm_provider=payload.llm_provider,
            llm_primary_model=payload.llm_primary_model,
            llm_backup_model=payload.llm_backup_model,
            llm_auto_refresh=payload.llm_auto_refresh,
        )
    )
    db.commit()
    return LlmSettingsOut(
        **payload.model_dump(),
        minimax_configured=_configured("minimax", settings),
        deepseek_configured=_configured("deepseek", settings),
    )


@router.get("/models")
def list_models(
    provider: str = Query(pattern="^(minimax|deepseek)$"),
    refresh: bool = Query(False),  # 手动刷新旁路 24h 缓存（对抗审查 F7）
    settings: Settings = Depends(get_settings),
) -> dict:
    if not _configured(provider, settings):
        label = {"minimax": "MiniMax", "deepseek": "DeepSeek"}.get(provider, provider)
        raise HTTPException(503, f"{label} 的 AI 密钥尚未配置")
    try:
        models = fetch_chat_models(provider, settings, refresh=refresh)
    except ProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"provider": provider, "models": models}
