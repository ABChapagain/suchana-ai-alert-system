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

    def run(self):
        import cv2

        active = False
        with ApiClient(self.config).client as client:
            while not self.done.is_set():
                jpeg = b""
                frame = self.latest
                if active and frame and time.monotonic() - frame[0] < 1:
                    pixels = frame[1]
                    scale = min(1, 800 / pixels.shape[1])
                    small = cv2.resize(pixels, None, fx=scale, fy=scale)
                    ok, encoded = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 76])
                    if ok:
                        jpeg = encoded.tobytes()
                try:
                    response = client.post("/api/v1/detector/preview", content=jpeg, timeout=2)
                    response.raise_for_status()
                    data = response.json()
                    # Close capture if the backend stops renewing permission.
                    self.enabled_until = (
                        time.monotonic() + 6 if data.get("camera_enabled") is True else 0
                    )
                    active = data.get("active") is True
                except (httpx.HTTPError, ValueError):
                    active = False
                self.done.wait(0.2 if active else 1.5)
