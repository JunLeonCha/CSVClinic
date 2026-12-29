"""Configuration validée au démarrage (variables d'environnement ou fichier .env)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = f"postgresql+psycopg://app:{PLACEHOLDER}@localhost:5432/csvclinic"
    storage_dir: Path = Path("./storage")
    # Valeurs par défaut = CV-01 (MVP). Les plafonds se relèvent par décision d'exploitation.
    max_upload_mb: int = Field(default=10, ge=1, le=1024)
    max_data_rows: int = Field(default=100_000, ge=1, le=10_000_000)
    # Taille d'un morceau traité en mémoire : borne la mémoire du worker, indépendamment du fichier.
    processing_chunk_rows: int = Field(default=20_000, ge=1_000, le=500_000)
    default_retention_hours: int = Field(default=24, ge=1, le=24)
    session_secret: SecretStr = SecretStr(PLACEHOLDER)
    session_ttl_hours: int = Field(default=12, ge=1, le=168)
    cookie_secure: bool = False
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:8080"]
    )
    docs_enabled: bool = True
    max_attempts: int = Field(default=3, ge=1, le=10)
    job_lease_seconds: int = Field(default=300, ge=10)
    worker_poll_seconds: float = Field(default=1.0, gt=0)
    purge_interval_seconds: int = Field(default=86400, ge=60)
    login_rate_limit: int = Field(default=10, ge=1)
    upload_rate_limit_per_hour: int = Field(default=60, ge=1)
    log_level: str = "INFO"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @model_validator(mode="after")
    def _refuse_placeholders_in_production(self) -> Settings:
        if self.app_env != "production":
            return self
        if (
            PLACEHOLDER in self.session_secret.get_secret_value()
            or PLACEHOLDER in self.database_url
        ):
            raise ValueError("Les valeurs d'exemple 'change-me' sont interdites en production.")
        if not self.cookie_secure:
            raise ValueError("COOKIE_SECURE doit valoir true en production.")
        return self
