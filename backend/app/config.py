"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Raahnuma backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Environment mode: production (default, secure) or development
    env: str = Field(default="production", validation_alias=AliasChoices("ENV", "env"))
    dev_auth_bypass: bool = Field(
        default=False,
        validation_alias=AliasChoices("DEV_AUTH_BYPASS", "dev_auth_bypass"),
    )
    dev_auth_uid: str = Field(
        default="dev-student-uid",
        validation_alias=AliasChoices("DEV_AUTH_UID", "dev_auth_uid"),
    )

    # Gemini API (read strictly from env; never hardcoded)
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_embedding_model: str = ""
    gemini_embedding_dim: int = 0

    # Firebase / Google Cloud
    firebase_project_id: str = ""
    firebase_credentials_json: str = Field(
        default="",
        validation_alias=AliasChoices(
            "FIREBASE_SERVICE_ACCOUNT_JSON",
            "FIREBASE_CREDENTIALS_JSON",
            "firebase_credentials_json",
        ),
    )
    firebase_credentials_path: str = Field(
        default="",
        validation_alias=AliasChoices(
            "GOOGLE_APPLICATION_CREDENTIALS",
            "FIREBASE_CREDENTIALS_PATH",
            "firebase_credentials_path",
        ),
    )

    # Server & security
    cors_origins: str = Field(
        default="",
        validation_alias=AliasChoices("ALLOWED_ORIGINS", "CORS_ORIGINS", "cors_origins"),
    )
    port: int = 8000
    max_upload_mb: int = 25
    max_pdf_pages: int = Field(
        default=300,
        validation_alias=AliasChoices("MAX_PAGES", "MAX_PDF_PAGES", "max_pdf_pages"),
    )
    processing_timeout_seconds: int = 120
    rate_limit_per_minute: int = 60
    strict_rate_limit_per_minute: int = 15
    daily_model_call_cap: int = 100
    max_courses_per_user: int = 20
    max_concurrent_ingests_per_user: int = 2
    max_chat_message_length: int = 4000
    course_ttl_days: int = 30
    chunk_cache_ttl_seconds: int = 300
    chunk_cache_max_courses: int = 5
    agent_max_rounds: int = 8
    agent_time_budget_seconds: float = 60.0
    agent_max_output_tokens: int = 2048

    def get_cors_origins(self) -> list[str]:
        """Return configured CORS origins as a sanitized list."""
        if not self.cors_origins.strip():
            return ["http://localhost:3000"]
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]

    def validate_security_posture(self) -> None:
        """Refuse insecure dev-bypass configuration outside explicit development mode."""
        normalized_env = self.env.strip().lower()
        if self.dev_auth_bypass and normalized_env != "development":
            raise RuntimeError(
                "DEV_AUTH_BYPASS cannot be enabled when ENV is not 'development'."
            )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
