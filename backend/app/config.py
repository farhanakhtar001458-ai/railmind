"""Application configuration using Pydantic Settings (environment-driven, zero hardcoded secrets)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for RailMind backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "RailMind API"
    app_env: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    debug: bool = False

    # Database: defaults to local SQLite; override with postgresql+psycopg://... in production.
    database_url: str = Field(
        default="sqlite:///./railmind.db",
        description="SQLAlchemy database URL (PostgreSQL or SQLite fallback)",
    )

    # CORS allowlist (comma-separated origins)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Simulation defaults
    default_seed: int = 42
    default_step_size_sec: int = 10
    dataset_version: str = "bij-synth-v1.0"
    solver_time_limit_sec: float = 3.0

    # Rate limiting (requests per minute per client IP on mutating endpoints)
    rate_limit_per_min: int = 120

    # Optional external LLM enrichment (core simulation runs 100% deterministically without it)
    llm_provider: str | None = None
    llm_api_key: str | None = None

    # Model artifact storage
    model_dir: str = str(Path(__file__).resolve().parent.parent / "artifacts" / "models")

    # Max retries in LangGraph orchestrator
    agent_max_retries: int = 2
    agent_timeout_sec: float = 10.0

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly without wildcard credentials risk."""
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]
        return origins or ["http://localhost:3000"]

    @property
    def llm_mode(self) -> str:
        """Report whether optional LLM narrative enrichment is enabled."""
        if self.llm_api_key and self.llm_provider:
            return "llm_enhanced"
        return "offline_deterministic"


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
