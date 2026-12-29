"""Thread-safe detector operational state and heartbeat payload builder."""

import threading
from datetime import UTC, datetime

from detector.config import sanitize_error_text


class DetectorState:
    def __init__(self, config, model_name: str):
        self.config = config
        self.model_name = model_name
        self.lock = threading.RLock()
        self.detection_enabled: bool = False
        self.authority_source: str = "none"
        self.camera_healthy: bool = False
        self.inference_ready: bool = False
        self.backend_connected: bool = False
        self.queue_healthy: bool = True
        self.reconnecting: bool = False
        self.shutting_down: bool = False
        self.last_frame_at: datetime | None = None
        self.last_inference_at: datetime | None = None
        self.last_settings_at: datetime | None = None
        self.last_error: str | None = None
        self.pending_events: int = 0
        self.rejected_events: int = 0
        self.oldest_pending_age_seconds: float = 0.0

    def update(self, **kwargs):
        with self.lock:
            for key, value in kwargs.items():
                if key == "last_error" and value is not None:
                    value = sanitize_error_text(value, self.config)
                setattr(self, key, value)

    def compute_state(self) -> str:
        with self.lock:
            if not self.inference_ready:
                return "error"
            if not self.queue_healthy:
                return "error"
            if not self.detection_enabled:
                return "paused"
            if not self.camera_healthy and not self.reconnecting and self.last_error:
                return "error"
            if (
                not self.camera_healthy
                or not self.backend_connected
                or self.authority_source != "online"
                or self.pending_events > 0
                or self.rejected_events > 0
            ):
                return "degraded"
            return "active"

    def heartbeat_payload(self, *, shutting_down: bool = False) -> dict:
        with self.lock:
            state = self.compute_state()
            monitoring_active = bool(
                not shutting_down
                and self.detection_enabled
                and self.camera_healthy
                and self.inference_ready
            )
            return {
                "detector_id": self.config.detector_id,
                "monitoring_active": monitoring_active,
                "state": state,
                "model_name": self.model_name,
                "model_profile": self.config.model_profile,
                "camera_source": self.config.camera_source,
                "source_type": self.config.source_type,
                "detection_enabled": self.detection_enabled,
                "camera_healthy": self.camera_healthy,
                "inference_ready": self.inference_ready,
                "backend_connected": self.backend_connected,
                "queue_healthy": self.queue_healthy,
                "last_frame_at": self.last_frame_at.astimezone(UTC).isoformat() if self.last_frame_at else None,
                "last_inference_at": self.last_inference_at.astimezone(UTC).isoformat() if self.last_inference_at else None,
                "last_settings_at": self.last_settings_at.astimezone(UTC).isoformat() if self.last_settings_at else None,
                "settings_source": self.authority_source,
                "pending_events": self.pending_events,
                "rejected_events": self.rejected_events,
                "oldest_pending_age_seconds": round(self.oldest_pending_age_seconds, 2),
                "last_error": self.last_error,
                "shutting_down": shutting_down,
            }
