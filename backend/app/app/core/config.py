from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)
    app_env: str = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dellivery"
    redis_url: str | None = None
    langchain_model: str = "gpt-4.1-mini"
    openai_api_key: str | None = None
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_project: str = "dellivery-ai-recovery"
    default_country_code: str = "IN"
    pii_encryption_key: str | None = None
    otp_ttl_seconds: int = Field(default=300, ge=60, le=900)
    otp_max_attempts: int = Field(default=5, ge=1, le=10)

@lru_cache
def get_settings() -> Settings:
    return Settings()
