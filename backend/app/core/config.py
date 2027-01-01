from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "Tender Intelligence API"
    log_level: str = "INFO"

    database_url: str = Field(default="")
    supabase_url: str = Field(default="")
    supabase_service_role_key: str = Field(default="")
    supabase_storage_bucket: str = Field(default="tender-documents")
    local_storage_dir: str = Field(default=".local_storage")
    upstash_redis_rest_url: str = Field(default="")
    upstash_redis_rest_token: str = Field(default="")
    max_pdf_upload_bytes: int = Field(default=524_288_000, ge=1024)
    max_pdf_pages: int = Field(default=1000, ge=1, le=20000)
    pdf_index_batch_size: int = Field(default=64, ge=8, le=512)
    rag_min_cosine_similarity: float = Field(default=0.28, ge=0.0, le=1.0)
    rate_limit_enabled: bool = True
    sentry_dsn: str = Field(default="")
    worker_poll_seconds: float = Field(default=5.0, ge=0.5, le=60.0)
    worker_lease_seconds: int = Field(default=120, ge=15, le=1800)
    supabase_jwt_secret: str = Field(default="")
    jwt_expire_minutes: int = Field(default=15, ge=5, le=60)
    refresh_token_expire_days: int = Field(default=30, ge=1, le=90)
    resend_api_key: str = Field(default="")
    resend_api: str = Field(default="")
    resend_from_email: str = Field(default="Tender Intelligence <onboarding@resend.dev>")
    auth_max_failed_attempts: int = Field(default=3, ge=1, le=10)
    auth_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    auth_otp_expire_minutes: int = Field(default=10, ge=1, le=60)
    auth_login_otp_required: bool = True
    redis_url: str = Field(default="redis://localhost:6379/0")

    llm_provider: Literal["auto", "groq", "gemini", "extractive"] = "auto"
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="llama-3.3-70b-versatile")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    embedding_provider: Literal["auto", "gemini", "local"] = "auto"
    gemini_embedding_model: str = Field(default="gemini-embedding-001")
    embedding_model: str = Field(default="intfloat/multilingual-e5-base")
    embedding_dimension: int = Field(default=768)
    enable_transformer_ocr: bool = False
    handwriting_ocr_model: str = Field(default="microsoft/trocr-base-handwritten")

    allowed_origins: str = (
        "https://frontend-two-sigma-94.vercel.app,"
        "http://localhost:3002,http://127.0.0.1:3002,"
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:29,http://127.0.0.1:29,"
        "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173"
    )

    crawl_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    crawl_max_response_bytes: int = Field(default=5_242_880, ge=1024, le=20_971_520)
    crawl_max_pages: int = Field(default=5, ge=1, le=50)
    crawl_max_items: int = Field(default=100, ge=1, le=1000)
    crawl_user_agent: str = "TenderIntelligenceBot/0.1 (+https://example.invalid/bot)"

    allow_dev_auth_bypass: bool = True
    dev_default_org_id: UUID = UUID("00000000-0000-0000-0000-000000000001")
    dev_default_actor_id: str = "dev-operator"

    @field_validator("allow_dev_auth_bypass")
    @classmethod
    def forbid_dev_bypass_in_production(cls, v: bool, info: object) -> bool:
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and v:
            raise ValueError("ALLOW_DEV_AUTH_BYPASS must be false in production.")
        return v

    @property
    def effective_resend_api_key(self) -> str:
        """Accept either RESEND_API_KEY or RESEND_API from environment."""
        return (self.resend_api_key or self.resend_api).strip()

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    def require_database_url(self) -> str:
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is required but not configured.")
        return self.database_url

    def require_jwt_secret(self) -> str:
        if not self.supabase_jwt_secret:
            raise RuntimeError("SUPABASE_JWT_SECRET is required to issue or verify tokens.")
        return self.supabase_jwt_secret

    @property
    def sqlalchemy_database_url(self) -> str:
        """Normalize Postgres URLs to SQLAlchemy's psycopg3 dialect."""
        raw = self.require_database_url().strip()
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
