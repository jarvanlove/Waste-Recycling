from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://waste:waste@localhost:5432/waste_recycling"
    cors_origins: str = "http://localhost:5173"
    openai_base_url: str = ""
    openai_api_key: str = ""
    openai_model: str = "deepseek-chat"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
