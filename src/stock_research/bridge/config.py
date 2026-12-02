"""Bridge configuration is independent of the application's database settings."""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class BridgeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BREEZE_BRIDGE_", extra="ignore", env_file=None)

    token: SecretStr
    storage_dir: Path
    queue_capacity: int = Field(default=8, ge=1, le=100)
    max_job_records: int = Field(default=1000, ge=1, le=10000)
    max_request_bytes: int = Field(default=8192, ge=512, le=65536)
    request_timeout_seconds: int = Field(default=10, ge=1, le=60)
    max_csv_bytes: int = Field(default=2_000_000, ge=1024, le=20_000_000)
    max_range_days: int = Field(default=1097, ge=1, le=1097)
    timeout_seconds: int = Field(default=300, ge=1, le=3600)
    max_attempts: int = Field(default=2, ge=1, le=3)
    pace_seconds: float = Field(default=1.0, ge=1.0, le=60, allow_inf_nan=False)
    retry_seconds: float = Field(default=2.0, ge=1.0, le=300, allow_inf_nan=False)
    retention_seconds: int = Field(default=86400, ge=60, le=604800)

    @field_validator("token")
    @classmethod
    def strong_token(cls, value: SecretStr) -> SecretStr:
        token = value.get_secret_value()
        if not 32 <= len(token) <= 256 or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError("Use a random ASCII bridge token of 32-256 non-whitespace characters")
        return value

    @field_validator("storage_dir")
    @classmethod
    def absolute_storage(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Bridge storage must be an absolute private directory")
        return value
