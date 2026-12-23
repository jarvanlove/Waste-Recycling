from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# server/app/config.py → 仓库根目录的 .env
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    database_url: str  # 无默认值：缺失即明确报错，不静默连错库
    admin_token: str = ""  # 管理端静态令牌（保留给 verify 脚本与平滑过渡）；未配置时管理接口返回 503
    admin_password: str = ""  # 管理端密码登录口令（0.22.0）；留空则回退校验 admin_token 原值
    admin_session_ttl_seconds: int = 43200  # 密码登录会话 12 小时
    cors_origins: str = "http://localhost:5173"
    # 微信小程序（code2session，0.13.0）：空 = 未配置，/api/auth/login 返回 503
    wechat_appid: str = ""
    wechat_secret: str = ""
    # 微信订阅消息模板 ID（0.25.0）：空 = 未配置，通知服务记 skipped 不发送不报错
    wechat_tpl_accept: str = ""
    wechat_tpl_reslot: str = ""
    wechat_tpl_done: str = ""
    # mock 登录闸（0.13.0）：True = 放行 mock- 前缀免验签直通；默认 False（0.14.0 修复轮：
    # 防生产漏配开旁路），开发 .env 显式置 true
    mock_login_enabled: bool = False
    # 会话凭证签名密钥（0.14.0，V2 加固）：空 = 登录与 Bearer 受保护端点返 503；
    # 生产必须强随机（secrets.token_hex(32)），轮换即全量会话吊销
    session_secret: str = ""
    session_ttl_seconds: int = 604800
    # LLM 供应商（0.13.0）：key 只走 .env 不落库；模型选择走 site_settings 单例
    minimax_api_key: str = ""
    minimax_base_url: str = ""
    deepseek_api_key: str = ""
    deepseek_base_url: str = ""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
