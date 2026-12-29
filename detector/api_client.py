import logging

import httpx

logger = logging.getLogger(__name__)


class DeliveryError(Exception):
    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


class ApiClient:
    def __init__(self, config, client: httpx.Client | None = None):
        self.client = client or httpx.Client(
            base_url=config.backend_url.rstrip("/"),
            headers={"X-Detector-Key": config.detector_api_key.get_secret_value()},
            timeout=httpx.Timeout(8, connect=3),
        )

    def settings_document(self):
        response = self.client.get("/api/v1/detector/settings")
        response.raise_for_status()
        return response.json()

    def settings(self) -> tuple[float, int]:
        response = self.client.get("/api/v1/detector/settings")
        response.raise_for_status()
        data = response.json()
        threshold, cooldown = (
            float(data["confidence_threshold"]),
            int(data["alert_cooldown_seconds"]),
        )
        if not 0.10 <= threshold <= 0.99 or not 1 <= cooldown <= 3600:
            raise ValueError("Invalid settings received")
        return threshold, cooldown

    def heartbeat(self, active_or_payload, model_name: str | None = None, camera_source: str | None = None):
        if isinstance(active_or_payload, dict):
            payload = active_or_payload
        else:
            payload = {
                "monitoring_active": bool(active_or_payload),
                "model_name": model_name,
                "camera_source": camera_source,
            }
        response = self.client.post("/api/v1/detector/heartbeat", json=payload)
        response.raise_for_status()

    def send_detection(self, metadata: dict, jpeg: bytes) -> dict:
        try:
            response = self.client.post(
                "/api/v1/detector/detections",
                data=metadata,
                files={"image": ("capture.jpg", jpeg, "image/jpeg")},
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not data.get('id'):
                raise ValueError('Missing durable acceptance acknowledgement')
            return data
        except httpx.HTTPStatusError as exc:
            # Keep auth/throttle failures pending; quarantine other permanent rejections.
            raise DeliveryError(
                f"Backend rejected event: HTTP {exc.response.status_code}",
                retryable=exc.response.status_code >= 500 or exc.response.status_code in (401, 403, 408, 429),
            ) from exc
        except (httpx.RequestError, ValueError) as exc:
            raise DeliveryError("Backend unreachable or response malformed") from exc

    def close(self):
        self.client.close()
