import logging
import queue
import threading
import time

from detector.api_client import ApiClient, DeliveryError

logger = logging.getLogger(__name__)


class NetworkWorker(threading.Thread):
    """Keep slow network calls off the capture loop. One pending event bounds memory."""

    def __init__(self, config, model_name):
        super().__init__(name="detector-network", daemon=True)
        self.config, self.model_name = config, model_name
        self.settings = (config.confidence_threshold, config.alert_cooldown_seconds)
        self.events = queue.Queue(maxsize=1)
        self.stop_event = threading.Event()
        self.last_frame = 0.0
        self.active = False

    def submit(self, metadata, jpeg):
        try:
            self.events.put_nowait((metadata, jpeg))
            return True
        except queue.Full:
            return False

    def run(self):
        client = ApiClient(self.config)
        last_heartbeat = last_settings = float("-inf")
        reported = None
        pending, attempts, retry_at = None, 0, 0.0
        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                if now - last_settings >= self.config.settings_poll_seconds:
                    try:
                        self.settings = client.settings()
                    except Exception as exc:
                        logger.warning(
                            "settings_fetch_failed type=%s using_last_known_settings",
                            type(exc).__name__,
                        )
                    last_settings = time.monotonic()
                monitoring = self.active and now - self.last_frame < 30
                if reported != monitoring or now - last_heartbeat >= self.config.heartbeat_seconds:
                    reported = monitoring
                    try:
                        client.heartbeat(
                            monitoring,
                            self.model_name,
                            self.config.camera_source,
                        )
                    except Exception as exc:
                        logger.warning("heartbeat_failed type=%s", type(exc).__name__)
                    last_heartbeat = time.monotonic()
                if pending is None:
                    try:
                        pending = self.events.get_nowait()
                        attempts, retry_at = 0, 0.0
                    except queue.Empty:
                        pass
                if pending is not None and now >= retry_at:
                    try:
                        result = client.send_detection(*pending)
                        logger.info("detection_sent detection_id=%s", result.get("id"))
                        pending = None
                    except DeliveryError as exc:
                        attempts += 1
                        logger.warning(
                            "detection_delivery_failed attempt=%s reason=%s", attempts, exc
                        )
                        if not exc.retryable or attempts >= 5:
                            logger.error("event_dropped delivery_not_confirmed")
                            pending = None
                        else:
                            retry_at = time.monotonic() + min(30, 2**attempts)
                self.stop_event.wait(0.1)
        finally:
            try:
                client.heartbeat(False, self.model_name, self.config.camera_source)
            except Exception:
                logger.warning("shutdown_heartbeat_failed")
            client.close()

    def stop(self):
        self.active = False
        self.stop_event.set()
        self.join(timeout=12)
