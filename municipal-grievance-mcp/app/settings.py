from functools import lru_cache
from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MCP_', env_file='.env', extra='ignore')
    backend_url: HttpUrl = 'http://api:8000'
    public_url: HttpUrl = 'http://localhost:8001/mcp'
    service_token: SecretStr = SecretStr('')
    confirmation_secret: SecretStr = Field(min_length=32)
    redis_url: str = 'redis://redis:6379/1'
    requests_per_minute: int = Field(default=30, ge=1, le=1000)
    timeout_seconds: float = Field(default=20, gt=0, le=120)
    allowed_hosts: list[str] = ['localhost', '127.0.0.1', 'localhost:*', '127.0.0.1:*']


@lru_cache
def settings() -> Settings:
    return Settings()
