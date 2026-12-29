import logging
import random
import threading
import time
from datetime import UTC, datetime

from detector.api_client import ApiClient, DeliveryError
from detector.state import DetectorState
from detector.storage import AuthorityDecision, Outbox, SettingsCache

logger = logging.getLogger(__name__)


def retry_delay(attempt, jitter=random.random):
    return min(300, 2 ** min(attempt, 8)) * (0.75 + jitter() * 0.25)


class NetworkWorker(threading.Thread):
    """Single delivery owner; durable enqueue is separate from network attempts."""

    def __init__(self, config, model_name):
        super().__init__(name="detector-network", daemon=True)
        self.config, self.model_name = config, model_name
        self.outbox = Outbox(config.queue_path, config.queue_max_events, config.queue_max_bytes)
        self.cache = SettingsCache(config.settings_cache_path)
        self.state = DetectorState(config, model_name)
        self.stop_event = threading.Event()
        self.last_frame = 0.0
        self.active = False
        self.connected = False
        self._authority_lock = threading.RLock()
        self._authority = self._evaluate_authority(connected=False)
        self.settings = self._authority.settings
        self._sync_state_from_authority(self._authority)

    def _evaluate_authority(self, connected: bool) -> AuthorityDecision:
        return self.cache.evaluate_authority(
            self.config.settings_max_age_seconds,
            (self.config.confidence_threshold, self.config.alert_cooldown_seconds),
            connected=connected,
        )

    def _sync_state_from_authority(self, decision: AuthorityDecision):
        self.settings = decision.settings
        self.state.update(
            detection_enabled=decision.authorized,
            authority_source=decision.source,
        )

    @property
    def authorized(self) -> bool:
        with self._authority_lock:
            decision = self._evaluate_authority(connected=self.connected)
            self._authority = decision
            self._sync_state_from_authority(decision)
            return decision.authorized

    def submit(self, metadata, jpeg):
        try:
            return self.outbox.accept(metadata, jpeg, self.settings[1])
        except Exception:
            logger.exception("durable_enqueue_failed event_not_accepted")
            self.state.update(queue_healthy=False, last_error="Durable queue write failed")
            return False

    def deliver_once(self, client):
        event = self.outbox.due()
        if not event:
            return
        identifier, metadata, jpeg, attempts = event
        try:
            result = client.send_detection(metadata, jpeg)
            self.outbox.outcome(identifier, "delivered")
            self.connected = True
            self.state.update(backend_connected=True)
            logger.info("durable_event_acknowledged event_id=%s detection_id=%s", identifier, result["id"])
        except DeliveryError as exc:
            self.connected = False
            self.state.update(backend_connected=False)
            delay = retry_delay(attempts + 1)
            self.outbox.outcome(
                identifier,
                "pending" if exc.retryable else "rejected",
                str(exc),
                time.time() + delay,
            )
            logger.warning(
                "delivery_failed event_id=%s retryable=%s retry_in=%.1f reason=%s",
                identifier,
                exc.retryable,
                delay,
                exc,
            )

    def poll_settings(self, client):
        try:
            doc = client.settings_document()
            self.cache.save(doc)
            self.connected = True
            self.state.update(
                backend_connected=True,
                last_settings_at=datetime.now(UTC),
            )
        except Exception as exc:
            self.connected = False
            self.state.update(backend_connected=False)
            logger.warning(
                "settings_unavailable type=%s cache_available=%s",
                type(exc).__name__,
                self.cache.value is not None,
            )
        with self._authority_lock:
            self._authority = self._evaluate_authority(connected=self.connected)
            self._sync_state_from_authority(self._authority)

    def _refresh_queue_stats(self):
        try:
            stats = self.outbox.stats()
            self.state.update(
                queue_healthy=True,
                pending_events=stats.get("pending", 0),
                rejected_events=stats.get("rejected", 0),
                oldest_pending_age_seconds=stats.get("oldest_pending_age", 0.0),
            )
            return stats
        except Exception as exc:
            self.state.update(queue_healthy=False, last_error=f"Queue stats failed: {type(exc).__name__}")
            logger.exception("queue_storage_unavailable")
            return None

    def run(self):
        # POSIX advisory ownership: one active delivery loop per database.
        import fcntl

        ownership = self.config.queue_path.with_suffix(".worker.lock").open("a")
        try:
            fcntl.flock(ownership, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            ownership.close()
            logger.error("delivery_owner_already_running; this worker will not deliver")
            return
        client = ApiClient(self.config)
        last_heartbeat = last_settings = float("-inf")
        last_reported_state = None
        try:
            while not self.stop_event.is_set():
                now = time.monotonic()
                if now - last_settings >= self.config.settings_poll_seconds:
                    self.poll_settings(client)
                    last_settings = time.monotonic()
                else:
                    # Re-evaluate cached authority for local pause/freshness expiry between polls.
                    with self._authority_lock:
                        self._authority = self._evaluate_authority(connected=self.connected)
                        self._sync_state_from_authority(self._authority)
                if self.stop_event.is_set():
                    break
                stats = self._refresh_queue_stats()
                current_state = self.state.compute_state()
                if last_reported_state != current_state or now - last_heartbeat >= self.config.heartbeat_seconds:
                    last_reported_state = current_state
                    try:
                        client.heartbeat(self.state.heartbeat_payload(shutting_down=False))
                    except Exception as exc:
                        self.connected = False
                        self.state.update(backend_connected=False)
                        logger.warning("heartbeat_failed type=%s", type(exc).__name__)
                    if stats is not None:
                        logger.info(
                            "delivery_status state=%s connected=%s authority=%s queue=%s",
                            current_state,
                            self.connected,
                            self._authority.source,
                            stats,
                        )
                    last_heartbeat = time.monotonic()
                if self.stop_event.is_set():
                    break
                try:
                    self.deliver_once(client)
                except Exception:
                    logger.exception("delivery_storage_or_worker_error event_retained")
                    self.stop_event.wait(2)
                self.stop_event.wait(0.1)
        finally:
            try:
                client.heartbeat(self.state.heartbeat_payload(shutting_down=True))
            except Exception:
                logger.warning("shutdown_heartbeat_failed")
            client.close()
            ownership.close()

    def stop(self):
        self.active = False
        self.state.update(detection_enabled=False, shutting_down=True)
        self.stop_event.set()
        self.join(timeout=20)
        if self.is_alive():
            logger.warning("worker_shutdown_timeout pending_records_remain_durable")
