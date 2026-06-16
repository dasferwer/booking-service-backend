from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Booking Service"
    environment: str = "local"

    database_url: str = Field(
        default="postgresql+psycopg://booking_user:booking_password@localhost:5432/bookings"
    )
    redis_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    booking_failure_probability: float = Field(default=0.15, ge=0.0, le=1.0)
    celery_max_retries: int = Field(default=3, ge=0)
    celery_retry_base_delay_seconds: int = Field(default=2, ge=1)

    rate_limit_per_minute: int = Field(default=60, ge=1)
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
