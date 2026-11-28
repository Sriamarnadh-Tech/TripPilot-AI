
"""
Centralized configuration management for Trip Pilot AI.

Loads application settings from environment variables and validates
configuration before the application starts.

Security-sensitive values and operational settings must be explicitly
provided through the environment or .env file.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Load and validate application-wide configuration."""

    # Application settings
    app_name: str
    app_env: Literal["development", "testing", "production"]
    debug: bool
    api_v1_prefix: str

    # Database settings
    database_url: str

    # Registration settings
    registration_default_active: bool

    # JWT settings
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256"]

    access_token_expire_minutes: int = Field(gt=0)
    refresh_token_expire_days: int = Field(gt=0)
    reset_token_expire_minutes: int = Field(gt=0)

    # Argon2id password hashing settings
    argon2_time_cost: int = Field(gt=0)
    argon2_memory_cost_kib: int = Field(gt=0)
    argon2_parallelism: int = Field(gt=0)
    argon2_hash_length: int = Field(gt=0)
    argon2_salt_length: int = Field(gt=0)

    # Logging settings
    log_level: str
    log_file_path: Path
    log_max_bytes: int = Field(gt=0)
    log_backup_count: int = Field(ge=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """
        Ensure the configured database URL uses PostgreSQL.

        Args:
            value: Database connection URL.

        Returns:
            str: Validated database connection URL.
        """

        supported_prefixes = (
            "postgresql://",
            "postgresql+psycopg://",
        )

        if not value.startswith(supported_prefixes):
            raise ValueError(
                "DATABASE_URL must contain a valid PostgreSQL connection URL."
            )

        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """
        Validate the API version prefix.

        Args:
            value: Configured API prefix.

        Returns:
            str: Normalized API prefix.
        """

        normalized_value = value.strip()

        if not normalized_value.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")

        if normalized_value.endswith("/"):
            raise ValueError("API_V1_PREFIX must not end with '/'.")

        return normalized_value

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """
        Validate the configured logging severity.

        Args:
            value: Configured logging level.

        Returns:
            str: Normalized logging level.
        """

        import logging

        normalized_value = value.strip().upper()

        resolved_level = getattr(logging, normalized_value, None)

        if not isinstance(resolved_level, int):
            raise ValueError("LOG_LEVEL must be a valid logging level.")

        return normalized_value

    @field_validator("log_file_path")
    @classmethod
    def validate_log_file_path(cls, value: Path) -> Path:
        """
        Validate the configured log file path.

        Args:
            value: Configured log file path.

        Returns:
            Path: Expanded log file path.
        """

        if not str(value).strip():
            raise ValueError("LOG_FILE_PATH cannot be empty.")

        return value.expanduser()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the cached application settings instance.

    Returns:
        Settings: Validated application configuration.
    """

    return Settings()
