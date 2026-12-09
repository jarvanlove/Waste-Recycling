from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# server/app/config.py → 仓库根目录的 .env
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    database_url: str  # 无默认值：缺失即明确报错，不静默连错库
    admin_token: str = ""  # 管理端写接口令牌；未配置时管理接口返回 503
    cors_origins: str = "http://localhost:5173"
    # 微信小程序（code2session，0.13.0）：空 = 未配置，/api/auth/login 返回 503
    wechat_appid: str = ""
    wechat_secret: str = ""
    # mock 登录闸（0.13.0）：True = 开发期放行 mock- 前缀 openid；生产 .env 置 false
    mock_login_enabled: bool = True
    # LLM 供应商（0.13.0）：key 只走 .env 不落库；模型选择走 site_settings 单例
    minimax_api_key: str = ""
    minimax_base_url: str = ""
    deepseek_api_key: str = ""
    deepseek_base_url: str = ""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
