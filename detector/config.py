from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DETECTOR_DIR = Path(__file__).resolve().parent


class DetectorConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=DETECTOR_DIR / ".env", extra="ignore")
    backend_url: str = "http://127.0.0.1:8000"
    detector_api_key: SecretStr
    camera_index: int = 0
    model_profile: Literal['elephant_v2', 'coco'] = 'elephant_v2'
    yolo_model_path: str = ''
    confirmation_hits: int = Field(default=3, ge=1, le=100)
    confirmation_window: int = Field(default=5, ge=1, le=100)
    observation_interval_seconds: float = Field(default=0.5, gt=0, le=30)
    confirmation_max_age_seconds: float = Field(default=5, gt=0, le=300)
    confidence_threshold: float = Field(default=0.35, ge=0.10, le=0.99)
    alert_cooldown_seconds: int = Field(default=30, ge=1, le=3600)
    heartbeat_seconds: int = Field(default=10, ge=1, le=30)
    settings_poll_seconds: int = Field(default=15, ge=1)
    show_preview: bool = True
    queue_path: Path = DETECTOR_DIR / 'runtime/events.sqlite3'
    settings_cache_path: Path = DETECTOR_DIR / 'runtime/settings.json'
    queue_max_events: int = Field(default=1000, ge=1)
    queue_max_bytes: int = Field(default=268435456, ge=1048576)

    @property
    def camera_source(self):
        return f"laptop-webcam-{self.camera_index}"

    @model_validator(mode='after')
    def validate_confirmation(self):
        for name in ("queue_path", "settings_cache_path"):
            value = getattr(self, name)
            setattr(self, name, (value if value.is_absolute() else DETECTOR_DIR / value).resolve())
        if self.confirmation_hits > self.confirmation_window:
            raise ValueError('CONFIRMATION_HITS must not exceed CONFIRMATION_WINDOW')
        if self.confirmation_max_age_seconds <= (self.confirmation_hits - 1) * self.observation_interval_seconds:
            raise ValueError('Confirmation age must allow the required observations')
        return self

    def model_path(self) -> tuple[str, bool]:
        default = '../ml/models/elephant_v2/weights/best.pt' if self.model_profile == 'elephant_v2' else 'model/yolo11n.pt'
        path = Path(self.yolo_model_path or default)
        if not path.is_absolute():
            path = DETECTOR_DIR / path
        path = path.resolve()
        if not path.is_file():
            raise FileNotFoundError(f'Missing {self.model_profile} weights: {path}. See detector/README.md artifact restoration; no fallback is permitted.')
        return str(path), self.model_profile == 'coco'
