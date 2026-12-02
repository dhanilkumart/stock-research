from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class LocalSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LOCAL_BREEZE_", extra="ignore", populate_by_name=True
    )

    bridge_url: str = Field(validation_alias="BREEZE_BRIDGE_URL")
    bridge_token: SecretStr = Field(validation_alias="BREEZE_BRIDGE_TOKEN")
    database_url: SecretStr = Field(validation_alias="DATABASE_URL")
    storage_dir: Path = ROOT / "data" / "breeze-local"
    connect_timeout: float = Field(default=5, ge=1, le=30, allow_inf_nan=False)
    request_timeout: float = Field(default=15, ge=1, le=60, allow_inf_nan=False)
    download_timeout: float = Field(default=120, ge=1, le=600, allow_inf_nan=False)
    poll_seconds: float = Field(default=2, ge=0.1, le=30, allow_inf_nan=False)
    poll_timeout: float = Field(default=1800, ge=1, le=86400, allow_inf_nan=False)
    import_timeout: int = Field(default=120, ge=1, le=3600)
    max_csv_bytes: int = Field(default=2_000_000, ge=1024, le=20_000_000)

    @field_validator("bridge_url")
    @classmethod
    def https_origin(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("Use a fixed HTTPS bridge origin without credentials, path or query")
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError("Invalid bridge port")
        return value.rstrip("/")

    @field_validator("bridge_token")
    @classmethod
    def token(cls, value: SecretStr) -> SecretStr:
        text = value.get_secret_value()
        if not 32 <= len(text) <= 256 or not text.isascii() or any(c.isspace() for c in text):
            raise ValueError("Invalid bridge token")
        return value

    @field_validator("storage_dir")
    @classmethod
    def absolute_storage(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Local operation storage must be absolute")
        return value
