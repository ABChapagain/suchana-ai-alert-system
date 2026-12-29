from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DETECTOR_DIR = Path(__file__).resolve().parent


def redact_rtsp_url(url: str) -> str:
    """Return RTSP URL with any embedded userinfo credentials removed."""
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.hostname:
        return "rtsp://redacted"
    host = parts.hostname
    if ":" in host:
        host = f"[{host}]"
    netloc = f"{host}:{parts.port}" if parts.port else host
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def sanitize_error_text(message: str, config=None) -> str:
    """Strip known RTSP credentials or API keys from error messages."""
    text = str(message)
    if config is not None:
        if config.rtsp_url is not None:
            raw_rtsp = config.rtsp_url.get_secret_value()
            if raw_rtsp:
                text = text.replace(raw_rtsp, redact_rtsp_url(raw_rtsp))
        raw_key = config.detector_api_key.get_secret_value()
        if raw_key:
            text = text.replace(raw_key, "***")
    return text[:300]


class DetectorConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=DETECTOR_DIR / ".env", extra="ignore")
    backend_url: str = "http://127.0.0.1:8000"
    detector_api_key: SecretStr
    detector_id: str = Field(default="detector-1", min_length=1, max_length=64)
    source_type: Literal["webcam", "video", "rtsp"] = "webcam"
    camera_index: int = Field(default=0, ge=0)
    video_path: str = ""
    video_loop: bool = False
    video_realtime: bool = True
    allow_video_alerts: bool = False
    rtsp_url: SecretStr | None = None
    model_profile: Literal["elephant_v2", "coco"] = "elephant_v2"
    yolo_model_path: str = ""
    confirmation_hits: int = Field(default=3, ge=1, le=100)
    confirmation_window: int = Field(default=5, ge=1, le=100)
    observation_interval_seconds: float = Field(default=0.5, gt=0, le=30)
    confirmation_max_age_seconds: float = Field(default=5, gt=0, le=300)
    confidence_threshold: float = Field(default=0.35, ge=0.10, le=0.99)
    alert_cooldown_seconds: int = Field(default=30, ge=1, le=3600)
    heartbeat_seconds: int = Field(default=5, ge=1, le=30)
    settings_poll_seconds: int = Field(default=15, ge=1, le=300)
    settings_max_age_seconds: int = Field(default=1800, ge=10, le=86400)
    reconnect_base_seconds: float = Field(default=1.0, gt=0, le=30)
    reconnect_max_seconds: float = Field(default=30.0, gt=0, le=300)
    show_preview: bool = True
    queue_path: Path = DETECTOR_DIR / "runtime/events.sqlite3"
    settings_cache_path: Path = DETECTOR_DIR / "runtime/settings.json"
    queue_max_events: int = Field(default=1000, ge=1)
    queue_max_bytes: int = Field(default=268435456, ge=1048576)

    @property
    def camera_source(self) -> str:
        if self.source_type == "video":
            return f"video-file:{Path(self.video_path).name}"[:100]
        if self.source_type == "rtsp" and self.rtsp_url is not None:
            return redact_rtsp_url(self.rtsp_url.get_secret_value())[:100]
        return f"laptop-webcam-{self.camera_index}"

    def resolved_video_path(self) -> Path:
        raw = Path(self.video_path.strip())
        if raw.is_absolute():
            return raw
        cwd_candidate = raw.resolve()
        if cwd_candidate.exists():
            return cwd_candidate
        return (DETECTOR_DIR / raw).resolve()

    @model_validator(mode="after")
    def validate_config(self):
        for name in ("queue_path", "settings_cache_path"):
            value = getattr(self, name)
            setattr(self, name, (value if value.is_absolute() else DETECTOR_DIR / value).resolve())
        if self.confirmation_hits > self.confirmation_window:
            raise ValueError("CONFIRMATION_HITS must not exceed CONFIRMATION_WINDOW")
        if self.confirmation_max_age_seconds <= (self.confirmation_hits - 1) * self.observation_interval_seconds:
            raise ValueError("Confirmation age must allow the required observations")
        if self.reconnect_max_seconds < self.reconnect_base_seconds:
            raise ValueError("RECONNECT_MAX_SECONDS must be >= RECONNECT_BASE_SECONDS")
        if self.source_type == "video" and not self.video_path.strip():
            raise ValueError("VIDEO_PATH is required when SOURCE_TYPE=video")
        if self.source_type == "rtsp":
            raw = self.rtsp_url.get_secret_value().strip() if self.rtsp_url is not None else ""
            if not raw or not raw.lower().startswith(("rtsp://", "rtsps://")):
                raise ValueError("RTSP_URL starting with rtsp:// or rtsps:// is required when SOURCE_TYPE=rtsp")
        return self

    def model_path(self) -> tuple[str, bool]:
        default = (
            "../ml/models/elephant_v2/weights/best.pt"
            if self.model_profile == "elephant_v2"
            else "model/yolo11n.pt"
        )
        path = Path(self.yolo_model_path or default)
        if not path.is_absolute():
            path = DETECTOR_DIR / path
        path = path.resolve()
        if not path.is_file():
            raise FileNotFoundError(
                f"Missing {self.model_profile} weights: {path}. See detector/README.md artifact restoration; no fallback is permitted."
            )
        return str(path), self.model_profile == "coco"
