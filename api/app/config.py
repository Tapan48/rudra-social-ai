"""Application settings, loaded from environment variables (and a local .env in dev)."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"

    # --- database ---
    database_url: str = "postgresql+psycopg://rudra:rudra@localhost:5433/rudra"

    # --- auth ---
    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 60 * 24
    # Demo account created by the seed. Override both in production; the defaults are for local dev and tests.
    demo_email: str = "demo@rudra.ai"
    demo_password: str = "Demo@12345"

    # --- AI ---
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 45.0
    ai_llm_claim_check: bool = True

    # --- queue ---
    queue_backend: Literal["local", "qstash", "inline"] = "local"
    qstash_token: str = ""
    qstash_url: str = ""  # optional regional QStash base URL
    qstash_current_signing_key: str = ""
    qstash_next_signing_key: str = ""
    api_public_url: str = "http://localhost:8000"  # where QStash calls back
    job_max_attempts: int = 3
    job_backoff_base_seconds: int = 30
    job_stuck_after_seconds: int = 300
    # Bearer secret for /internal/setup and /internal/sweep. Vercel Cron sends CRON_SECRET automatically.
    internal_cron_secret: str = Field(
        default="", validation_alias=AliasChoices("INTERNAL_CRON_SECRET", "CRON_SECRET")
    )

    # --- mock provider ---
    mock_failure_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    mock_latency_ms: int = 600

    # --- http ---
    cors_origins: str = "http://localhost:3000"

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        # Neon / Vercel give postgres:// or postgresql:// — force the psycopg3 driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.app_env == "production" and len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
