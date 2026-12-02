from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# server/app/config.py → 仓库根目录的 .env
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    database_url: str  # 无默认值：缺失即明确报错，不静默连错库
    admin_token: str = ""  # 管理端写接口令牌；未配置时管理接口返回 503
    cors_origins: str = "http://localhost:5173"
    openai_base_url: str = ""
    openai_api_key: str = ""
    openai_model: str = "deepseek-chat"

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
