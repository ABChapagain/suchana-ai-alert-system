"""Keep preview transport independent of alerts and inference."""

import threading
import time

import httpx

from detector.api_client import ApiClient


class Preview(threading.Thread):
    def __init__(self, config):
        super().__init__(daemon=True)
        self.config = config
        self.latest = None
        self.enabled_until = 0.0
        self.done = threading.Event()
        self.cache = None

    def _refresh_enabled_until(self, connected: bool = False):
        if self.cache is None:
            return
        decision = self.cache.evaluate_authority(
            self.config.settings_max_age_seconds,
            (self.config.confidence_threshold, self.config.alert_cooldown_seconds),
            connected=connected,
        )
        self.enabled_until = float("inf") if decision.authorized else 0.0

    def run(self):
        import cv2

        active = False
        with ApiClient(self.config).client as client:
            while not self.done.is_set():
                jpeg = b""
                frame = self.latest
                if active and frame and time.monotonic() - frame[0] < 1:
                    try:
                        pixels = frame[1]
                        scale = min(1, 800 / pixels.shape[1])
                        small = cv2.resize(pixels, None, fx=scale, fy=scale)
                        ok, encoded = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 76])
                        if ok:
                            jpeg = encoded.tobytes()
                    except Exception:
                        jpeg = b""
                self._refresh_enabled_until(connected=False)
                try:
                    response = client.post("/api/v1/detector/preview", content=jpeg, timeout=2)
                    response.raise_for_status()
                    data = response.json()
                    if self.cache is not None and self.cache.value:
                        if data.get("camera_enabled") is False:
                            self.enabled_until = 0.0
                        else:
                            self._refresh_enabled_until(connected=True)
                    active = data.get("active") is True
                except (httpx.HTTPError, ValueError, KeyError, TypeError, OSError):
                    active = False
                self.done.wait(0.2 if active else 1.5)
