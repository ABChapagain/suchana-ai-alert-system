from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    vapid_subject: str = "mailto:admin@example.com"
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")
    app_name: str = "Suchana"
    environment: Literal["development", "test", "production"] = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    mongodb_uri: SecretStr = SecretStr("mongodb://127.0.0.1:27017")
    mongodb_database: str = "suchana"
    jwt_secret: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(default=1440, ge=1, le=10080)
    detector_api_key: SecretStr
    upload_dir: Path = BACKEND_DIR / "uploads/detections"
    heartbeat_timeout_seconds: int = Field(default=15, ge=5, le=300)
    default_pause_minutes: int = Field(default=15, ge=1, le=1440)
    max_pause_minutes: int = Field(default=60, ge=1, le=1440)
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)

    @model_validator(mode="after")
    def validate_pause_policy(self):
        if self.default_pause_minutes > self.max_pause_minutes:
            raise ValueError("DEFAULT_PAUSE_MINUTES must not exceed MAX_PAUSE_MINUTES")
        return self

    @field_validator("jwt_secret", "detector_api_key")
    @classmethod
    def strong_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if len(secret) < 32 or "replace-with" in secret or secret == "change-me":
            raise ValueError(
                "Generate a random secret of at least 32 characters; run scripts/setup_local.py"
            )
        return value

    @field_validator("upload_dir")
    @classmethod
    def absolute_upload_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else BACKEND_DIR / value
