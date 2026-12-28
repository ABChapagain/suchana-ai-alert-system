import logging
import random
import threading
import time

from detector.api_client import ApiClient, DeliveryError
from detector.storage import Outbox, SettingsCache

logger = logging.getLogger(__name__)


def retry_delay(attempt, jitter=random.random):
    return min(300, 2 ** min(attempt, 8)) * (0.75 + jitter() * 0.25)


class NetworkWorker(threading.Thread):
    """Single delivery owner; durable enqueue is separate from network attempts."""

    def __init__(self, config, model_name):
        super().__init__(name='detector-network', daemon=True)
        self.config, self.model_name = config, model_name
        self.outbox = Outbox(config.queue_path, config.queue_max_events, config.queue_max_bytes)
        self.cache = SettingsCache(config.settings_cache_path)
        self.settings = (config.confidence_threshold, config.alert_cooldown_seconds)
        if self.cache.value:
            self.settings = (self.cache.value['confidence_threshold'], self.cache.value['alert_cooldown_seconds'])
        self.stop_event = threading.Event()
        self.last_frame = 0.0
        self.active = False
        self.connected = False

    def submit(self, metadata, jpeg):
        try:
            return self.outbox.accept(metadata, jpeg, self.settings[1])
        except Exception:
            logger.exception('durable_enqueue_failed event_not_accepted')
            return False

    def deliver_once(self, client):
        event = self.outbox.due()
        if not event:
            return
        identifier, metadata, jpeg, attempts = event
        try:
            result = client.send_detection(metadata, jpeg)
            self.outbox.outcome(identifier, 'delivered')
            self.connected = True
            logger.info('durable_event_acknowledged event_id=%s detection_id=%s', identifier, result['id'])
        except DeliveryError as exc:
            self.connected = False
            delay = retry_delay(attempts + 1)
            self.outbox.outcome(identifier, 'pending' if exc.retryable else 'rejected', str(exc), time.time() + delay)
            logger.warning('delivery_failed event_id=%s retryable=%s retry_in=%.1f reason=%s', identifier, exc.retryable, delay, exc)

    def run(self):
        # POSIX advisory ownership: one active delivery loop per database.
        import fcntl
        ownership = self.config.queue_path.with_suffix('.worker.lock').open('a')
        try:
            fcntl.flock(ownership, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            ownership.close()
            logger.error('delivery_owner_already_running; this worker will not deliver')
            return
        client = ApiClient(self.config)
        last_heartbeat = last_settings = float('-inf')
        reported = None
        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                if now - last_settings >= self.config.settings_poll_seconds:
                    try:
                        self.cache.save(client.settings_document())
                        value = self.cache.value
                        self.settings = (value['confidence_threshold'], value['alert_cooldown_seconds'])
                        self.connected = True
                    except Exception as exc:
                        self.connected = False
                        logger.warning('settings_unavailable type=%s cache_available=%s', type(exc).__name__, self.cache.value is not None)
                    last_settings = time.monotonic()
                if self.stop_event.is_set():
                    break
                monitoring = self.active and now - self.last_frame < 30
                if reported != monitoring or now - last_heartbeat >= self.config.heartbeat_seconds:
                    reported = monitoring
                    try:
                        client.heartbeat(monitoring, self.model_name, self.config.camera_source)
                    except Exception as exc:
                        self.connected = False
                        logger.warning('heartbeat_failed type=%s', type(exc).__name__)
                    try:
                        logger.info('delivery_status connected=%s cache_retrieved_at=%s queue=%s', self.connected, self.cache.value.get('retrieved_at') if self.cache.value else None, self.outbox.stats())
                    except Exception:
                        logger.exception('queue_storage_unavailable')
                    last_heartbeat = time.monotonic()
                if self.stop_event.is_set():
                    break
                try:
                    self.deliver_once(client)
                except Exception:
                    logger.exception('delivery_storage_or_worker_error event_retained')
                    self.stop_event.wait(2)
                self.stop_event.wait(0.1)
        finally:
            try:
                client.heartbeat(False, self.model_name, self.config.camera_source)
            except Exception:
                logger.warning('shutdown_heartbeat_failed')
            client.close()
            ownership.close()

    def stop(self):
        self.active = False
        self.stop_event.set()
        self.join(timeout=20)
        if self.is_alive():
            logger.warning('worker_shutdown_timeout pending_records_remain_durable')
