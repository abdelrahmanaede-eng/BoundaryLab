"""Application configuration loaded from environment variables."""
from __future__ import annotations

import hashlib
import logging
import secrets
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("boundarylab.config")

PLACEHOLDERS = {
    "",
    "CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_STRING",
    "CHANGE_ME_IN_PRODUCTION_FERNET_KEY",
    "REPLACE_WITH_A_LONG_RANDOM_SECRET_KEY",
    "REPLACE_WITH_A_FERNET_OR_RANDOM_KEY",
    "REPLACE_WITH_POSTGRES_PASSWORD",
    "REPLACE_WITH_LDAP_ADMIN_PASSWORD",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "BoundaryLab"
    APP_VERSION: str = "0.1.0-beta"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_STRING"
    ENCRYPTION_KEY: str = "CHANGE_ME_IN_PRODUCTION_FERNET_KEY"
    DATABASE_URL: str = "sqlite:///./boundarylab.db"
    FRONTEND_ORIGIN: str = "http://localhost:3000"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12
    RATE_LIMIT_PER_MINUTE: int = 240
    DEMO_AUTO_LOAD: bool = False
    ALLOW_EXTERNAL_INTEGRATIONS: bool = False
    ALLOWED_INTEGRATION_HOSTS: str = "localhost,127.0.0.1,mock.invalid"
    LLM_PROVIDER: str = "deterministic"
    LLM_API_BASE: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LOG_LEVEL: str = "INFO"
    POSTGRES_PASSWORD: str = "REPLACE_WITH_POSTGRES_PASSWORD"
    LDAP_ADMIN_PASSWORD: str = "REPLACE_WITH_LDAP_ADMIN_PASSWORD"

    @model_validator(mode="after")
    def validate_secrets(self) -> Settings:
        if self.ENVIRONMENT.lower() == "production":
            for name in ("SECRET_KEY", "ENCRYPTION_KEY", "POSTGRES_PASSWORD", "LDAP_ADMIN_PASSWORD"):
                if getattr(self, name) in PLACEHOLDERS:
                    raise ValueError(f"Production requires an explicit, non-default {name}")
            if len(self.SECRET_KEY) < 32:
                raise ValueError("Production SECRET_KEY must be at least 32 characters")
            if self.DEMO_AUTO_LOAD:
                raise ValueError("DEMO_AUTO_LOAD must be false in production")
        else:
            if self.SECRET_KEY in PLACEHOLDERS:
                self.SECRET_KEY = secrets.token_urlsafe(48)
                logger.warning("SECRET_KEY placeholder detected; generated an ephemeral random key for this process")
            if self.ENCRYPTION_KEY in PLACEHOLDERS:
                self.ENCRYPTION_KEY = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
                logger.warning("ENCRYPTION_KEY placeholder detected; generated an ephemeral random key for this process")
        return self

    @property
    def allowed_hosts(self) -> list[str]:
        return [h.strip().lower() for h in self.ALLOWED_INTEGRATION_HOSTS.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
