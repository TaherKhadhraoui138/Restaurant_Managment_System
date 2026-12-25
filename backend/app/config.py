import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    app_name: str = "Restaurant Order Management System"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    cors_origins: list[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get_jwt_secret(self) -> str:
        """Return configured JWT secret, or an ephemeral per-process secret in non-production."""
        if self.jwt_secret_key:
            return self.jwt_secret_key
        if self.app_env.lower() == "production":
            raise RuntimeError("JWT_SECRET_KEY environment variable must be set in production")
        return _EPHEMERAL_DEV_SECRET


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
