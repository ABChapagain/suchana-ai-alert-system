from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DETECTOR_DIR = Path(__file__).resolve().parent


class DetectorConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=DETECTOR_DIR / ".env", extra="ignore")
    backend_url: str = "http://127.0.0.1:8000"
    detector_api_key: SecretStr
    camera_index: int = 0
    yolo_model_path: str = "model/best.pt"
    allow_pretrained_fallback: bool = True
    confidence_threshold: float = Field(default=0.60, ge=0.10, le=0.99)
    alert_cooldown_seconds: int = Field(default=30, ge=1, le=3600)
    heartbeat_seconds: int = Field(default=10, ge=1, le=30)
    settings_poll_seconds: int = Field(default=15, ge=1)
    show_preview: bool = True

    @property
    def camera_source(self):
        return f"laptop-webcam-{self.camera_index}"

    def model_path(self) -> tuple[str, bool]:
        path = Path(self.yolo_model_path) if self.yolo_model_path else None
        if path is not None and not path.is_absolute():
            path = DETECTOR_DIR / path
        if path is not None and path.is_file():
            return str(path), False
        if not self.allow_pretrained_fallback:
            raise FileNotFoundError(
                "Configured YOLO model missing and pretrained fallback disabled"
            )
        return str(DETECTOR_DIR / "model/yolo11n.pt"), True
