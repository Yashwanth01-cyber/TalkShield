"""Application configuration loaded and validated from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"

_WEAK_SECRET_VALUES = {
    "changeme",
    "change_me",
    "secret",
    "default",
    "password",
    "dev-secret",
    "test-secret",
    "placeholder",
}

_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}


def _validate_secret_strength(
    secret: SecretStr | None,
    *,
    field_name: str,
    min_length: int,
) -> SecretStr | None:
    if secret is None:
        return None
    raw = secret.get_secret_value().strip()
    if not raw:
        return None
    lowered = raw.lower()
    if lowered in _WEAK_SECRET_VALUES or "change_me" in lowered:
        raise ValueError(f"{field_name} must not use a placeholder or weak secret value.")
    if len(raw) < min_length:
        raise ValueError(f"{field_name} must be at least {min_length} characters long.")
    return SecretStr(raw)


class Settings(BaseSettings):
    """Runtime settings for the TalkShield FastAPI service."""

    app_name: str = "TalkShield API"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    # Database configuration
    database_url: SecretStr | None = None
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_echo: bool = False

    # Phone normalization & HMAC-SHA256 configuration
    phone_hmac_secret: SecretStr | None = None
    phone_hmac_key_version: str = "v1"
    phone_hmac_previous_secrets: dict[str, SecretStr] = Field(default_factory=dict)
    default_phone_region: str | None = None

    # JWT Authentication configuration
    jwt_secret_key: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)

    # CORS configuration
    cors_allowed_origins: list[str] = Field(default_factory=list)

    # In-memory rate limiting (development/single-worker only)
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_auth_login: int = Field(default=10, ge=1, le=1000)
    rate_limit_auth_register: int = Field(default=5, ge=1, le=1000)
    rate_limit_lookup: int = Field(default=60, ge=1, le=10000)
    rate_limit_reports: int = Field(default=20, ge=1, le=1000)
    rate_limit_disputes: int = Field(default=10, ge=1, le=1000)

    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("app_name", "app_version", "host", "phone_hmac_key_version")
    @classmethod
    def _validate_non_empty_string(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Configuration string values must not be empty.")
        return cleaned

    @field_validator("jwt_algorithm")
    @classmethod
    def _validate_jwt_algorithm(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(
                f"JWT_ALGORITHM must be one of {sorted(_ALLOWED_JWT_ALGORITHMS)}."
            )
        return cleaned

    @field_validator("default_phone_region")
    @classmethod
    def _validate_phone_region(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            return None
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError(
                "DEFAULT_PHONE_REGION must be a 2-letter ISO 3166-1 alpha-2 region code."
            )
        return cleaned

    @field_validator("api_v1_prefix")
    @classmethod
    def _validate_api_prefix(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("api_v1_prefix must not be empty.")
        if not cleaned.startswith("/"):
            raise ValueError("api_v1_prefix must start with '/'.")
        if len(cleaned) > 1 and cleaned.endswith("/"):
            raise ValueError("api_v1_prefix must not end with '/'.")
        return cleaned

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        cleaned = value.get_secret_value().strip()
        if not cleaned:
            return None
        return SecretStr(cleaned)

    @field_validator("cors_allowed_origins")
    @classmethod
    def _validate_cors_origins(cls, value: list[str]) -> list[str]:
        cleaned_origins: list[str] = []
        for origin in value:
            cleaned = origin.strip()
            if not cleaned:
                continue
            if cleaned != "*" and not cleaned.startswith(("http://", "https://")):
                raise ValueError(
                    "CORS_ALLOWED_ORIGINS entries must start with 'http://' or 'https://'."
                )
            cleaned_origins.append(cleaned)
        return cleaned_origins

    @model_validator(mode="after")
    def _validate_environment_security(self) -> "Settings":
        if self.environment == "production" and self.debug:
            raise ValueError("DEBUG must be false when ENVIRONMENT is 'production'.")

        if self.environment in {"production", "staging"} and "*" in self.cors_allowed_origins:
            raise ValueError(
                "CORS_ALLOWED_ORIGINS must not contain '*' in staging or production."
            )

        if self.environment in {"production", "staging"}:
            if self.database_url is None:
                raise ValueError(
                    "DATABASE_URL must be configured in staging and production environments."
                )
            if self.phone_hmac_secret is None:
                raise ValueError(
                    "PHONE_HMAC_SECRET must be configured in staging and production environments."
                )
            if self.jwt_secret_key is None:
                raise ValueError(
                    "JWT_SECRET_KEY must be configured in staging and production environments."
                )
            self.phone_hmac_secret = _validate_secret_strength(
                self.phone_hmac_secret,
                field_name="PHONE_HMAC_SECRET",
                min_length=32,
            )
            self.jwt_secret_key = _validate_secret_strength(
                self.jwt_secret_key,
                field_name="JWT_SECRET_KEY",
                min_length=32,
            )
        else:
            self.phone_hmac_secret = _validate_secret_strength(
                self.phone_hmac_secret,
                field_name="PHONE_HMAC_SECRET",
                min_length=16,
            )
            self.jwt_secret_key = _validate_secret_strength(
                self.jwt_secret_key,
                field_name="JWT_SECRET_KEY",
                min_length=16,
            )

        validated_previous: dict[str, SecretStr] = {}
        min_prev_len = 32 if self.environment in {"production", "staging"} else 16
        for version, secret in self.phone_hmac_previous_secrets.items():
            clean_ver = version.strip()
            if not clean_ver:
                raise ValueError(
                    "Key version names in PHONE_HMAC_PREVIOUS_SECRETS must not be empty."
                )
            if clean_ver == self.phone_hmac_key_version:
                raise ValueError(
                    "PHONE_HMAC_PREVIOUS_SECRETS must not reuse the active PHONE_HMAC_KEY_VERSION."
                )
            validated = _validate_secret_strength(
                secret,
                field_name=f"PHONE_HMAC_PREVIOUS_SECRETS[{clean_ver}]",
                min_length=min_prev_len,
            )
            if validated is not None:
                validated_previous[clean_ver] = validated
        self.phone_hmac_previous_secrets = validated_previous
        return self

    @property
    def is_production(self) -> bool:
        """Return True when running in the production environment."""
        return self.environment == "production"

    def get_database_url(self) -> str | None:
        """Return the raw database URL string if configured, else None."""
        if self.database_url is None:
            return None
        return self.database_url.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance loaded from environment variables."""
    return Settings()
