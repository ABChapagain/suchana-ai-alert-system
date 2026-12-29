"""Run from the monorepo root: python -m detector.detector."""

import hashlib
import json
import logging
import threading
import time
from datetime import UTC, datetime
from uuid import uuid4

from detector.config import DetectorConfig, sanitize_error_text
from detector.logic import ConfirmationWindow, EventGate
from detector.models import load_model
from detector.preview import Preview
from detector.source import OpenCVSource, SourceOpenError
from detector.worker import NetworkWorker

logger = logging.getLogger(__name__)


class _PreviewWindow:
    """Optional local OpenCV GUI window that isolates display failures from detection."""

    def __init__(self, cv_module, enabled: bool):
        self.cv = cv_module
        self.enabled = enabled
        self.opened = False

    def show(self, frame) -> bool:
        if not self.enabled:
            return False
        try:
            self.cv.imshow("Suchana - Elephant monitoring", frame)
            self.opened = True
            return (self.cv.waitKey(1) & 0xFF) == ord("q")
        except Exception as exc:
            logger.warning("preview_window_disabled_on_error type=%s", type(exc).__name__)
            self.enabled = False
            self.close()
            return False

    def close(self):
        if not self.opened:
            return
        self.opened = False
        try:
            self.cv.destroyAllWindows()
        except Exception as exc:
            logger.warning("preview_window_close_failed type=%s", type(exc).__name__)


def _is_authorized(worker, preview) -> bool:
    if hasattr(worker, "authorized"):
        return bool(worker.authorized)
    return time.monotonic() < preview.enabled_until


def _update_state(worker, **kwargs):
    state = getattr(worker, "state", None)
    if state is not None:
        state.update(**kwargs)


def run_detector(
    config: DetectorConfig,
    *,
    model_loader=None,
    worker_factory=None,
    preview_factory=None,
    source_factory=None,
    stop_event: threading.Event | None = None,
    cv_module=None,
    metrics_callback=None,
):
    if cv_module is None:
        import cv2 as cv_module

    model_loader = model_loader or load_model
    worker_factory = worker_factory or NetworkWorker
    preview_factory = preview_factory or Preview
    source_factory = source_factory or OpenCVSource
    stop = stop_event or threading.Event()

    def wait(seconds: float):
        if stop_event is not None:
            stop_event.wait(seconds)
        else:
            time.sleep(seconds)
    model_name = (
        f"{config.model_profile} YOLO11n; "
        f"{config.confirmation_hits}/{config.confirmation_window} observations; "
        f"age={config.confirmation_max_age_seconds}s"
    )
    try:
        model, ids, checksum = model_loader(config)
    except Exception:
        from detector.api_client import ApiClient

        client = ApiClient(config)
        try:
            client.heartbeat(
                {
                    "detector_id": config.detector_id,
                    "monitoring_active": False,
                    "state": "error",
                    "model_name": f"{config.model_profile}: model load failed",
                    "model_profile": config.model_profile,
                    "camera_source": config.camera_source,
                    "source_type": config.source_type,
                    "inference_ready": False,
                    "last_error": "Model load failed",
                    "shutting_down": True,
                }
            )
        except Exception:
            logger.warning("Unable to report inactive status; backend heartbeat expiry applies")
        finally:
            client.close()
        raise

    logger.info(
        "model_loaded profile=%s sha256=%s classes=%s imgsz=640 source_type=%s source=%s",
        config.model_profile,
        checksum,
        ids,
        config.source_type,
        config.camera_source,
    )

    worker = worker_factory(config, model_name)
    _update_state(worker, inference_ready=True)
    preview = preview_factory(config)
    preview.cache = getattr(worker, "cache", None)
    source = source_factory(config, cv_module=cv_module)
    window = _PreviewWindow(cv_module, config.show_preview)
    gate = EventGate()
    confirmation = ConfirmationWindow(
        config.confirmation_hits,
        config.confirmation_window,
        config.confirmation_max_age_seconds,
        config.observation_interval_seconds,
    )
    previous_capture = None
    next_observation = float("-inf")
    failures = 0
    source_open = False

    try:
        worker.start()
        preview.start()
        while not stop.is_set():
            if not _is_authorized(worker, preview):
                confirmation.reset()
                previous_capture = None
                next_observation = float("-inf")
                failures = 0
                if source_open:
                    source.release()
                    source_open = False
                    logger.info("camera_released")
                preview.latest = None
                worker.active = False
                _update_state(worker, camera_healthy=False, reconnecting=False)
                window.close()
                wait(0.2)
                continue

            if not source_open:
                try:
                    source.open()
                    source_open = True
                    failures = 0
                    _update_state(worker, camera_healthy=True, reconnecting=False, last_error=None)
                    logger.info(
                        "camera_opened source_type=%s source=%s",
                        config.source_type,
                        config.camera_source,
                    )
                except SourceOpenError as exc:
                    confirmation.reset()
                    previous_capture = None
                    next_observation = float("-inf")
                    worker.active = False
                    err = sanitize_error_text(str(exc), config)
                    if exc.fatal:
                        _update_state(worker, camera_healthy=False, reconnecting=False, last_error=err)
                        logger.error("source_fatal_error message=%s", err)
                        raise
                    failures += 1
                    delay = min(
                        config.reconnect_max_seconds,
                        config.reconnect_base_seconds * (2 ** min(failures - 1, 6)),
                    )
                    _update_state(worker, camera_healthy=False, reconnecting=True, last_error=err)
                    logger.warning("source_open_failed retry_in=%.1fs reason=%s", delay, err)
                    wait(delay)
                    continue

            result = source.read(stop_event=stop)
            if result.eof:
                logger.info("video_eof source=%s", config.camera_source)
                confirmation.reset()
                previous_capture = None
                source.release()
                source_open = False
                preview.latest = None
                worker.active = False
                _update_state(worker, camera_healthy=False, reconnecting=False)
                break

            if not result.ok:
                confirmation.reset()
                previous_capture = None
                next_observation = float("-inf")
                source.release()
                source_open = False
                preview.latest = None
                worker.active = False
                failures += 1
                delay = min(
                    config.reconnect_max_seconds,
                    config.reconnect_base_seconds * (2 ** min(failures - 1, 6)),
                )
                _update_state(
                    worker,
                    camera_healthy=False,
                    reconnecting=True,
                    last_error=f"Capture read failed on {config.camera_source}",
                )
                logger.warning("camera_unavailable retry_in=%.1fs", delay)
                wait(delay)
                continue

            if result.looped:
                confirmation.reset()
                previous_capture = None
                next_observation = float("-inf")

            frame = result.frame
            obs_clock = result.observation_clock
            detected_at = result.detected_at or datetime.now(UTC)

            worker.active = True
            worker.last_frame = time.monotonic()
            _update_state(
                worker,
                camera_healthy=True,
                reconnecting=False,
                last_frame_at=datetime.now(UTC),
                last_error=None,
            )

            threshold, cooldown = worker.settings
            if obs_clock < next_observation:
                if config.source_type != "video" or config.video_realtime:
                    wait(0.005)
                continue
            next_observation = obs_clock + config.observation_interval_seconds

            # Identical capture bytes are conservatively not independent evidence.
            frame_id = hashlib.sha256(frame.tobytes()).digest()
            if frame_id == previous_capture:
                confirmation.observe(frame_id, False, obs_clock, (threshold, cooldown))
                continue
            previous_capture = frame_id

            inf_start = time.monotonic()
            results = model.predict(frame, classes=ids, conf=threshold, imgsz=640, verbose=False)[0]
            inf_end = time.monotonic()
            _update_state(worker, last_inference_at=datetime.now(UTC))
            annotated = frame.copy()
            elephants = []
            for box in results.boxes:
                confidence = float(box.conf[0])
                if int(box.cls[0]) not in ids or confidence < threshold:
                    continue
                x, y, right, bottom = map(round, box.xyxy[0].tolist())
                if right <= x or bottom <= y:
                    continue
                elephants.append(
                    {
                        "confidence": confidence,
                        "x": x,
                        "y": y,
                        "width": right - x,
                        "height": bottom - y,
                    }
                )
                color = (65, 215, 255)
                cv_module.rectangle(annotated, (x, y), (right, bottom), color, 3)
                cv_module.putText(
                    annotated,
                    f"#{len(elephants)} Elephant {confidence:.1%}",
                    (x, max(24, y - 8)),
                    cv_module.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    color,
                    2,
                )
            cv_module.putText(
                annotated,
                f"Elephants: {len(elephants)}",
                (12, 62),
                cv_module.FONT_HERSHEY_SIMPLEX,
                0.8,
                (65, 215, 255),
                2,
            )

            confidence = max((item["confidence"] for item in elephants), default=0.0)
            after_clock = obs_clock if (config.source_type == "video" and not config.video_realtime) else time.monotonic()
            confirmed = confirmation.observe(frame_id, bool(elephants), obs_clock, (threshold, cooldown))
            event_id = None
            accepted_mono = None
            # An observation that became stale during inference cannot create an event.
            if (
                confirmed
                and after_clock - obs_clock < config.confirmation_max_age_seconds
                and gate.eligible("elephant", confidence, threshold, cooldown, after_clock)
            ):
                if config.source_type == "video" and not config.allow_video_alerts:
                    gate.mark(after_clock)
                    logger.info(
                        "video_detection_suppressed confidence=%.3f media_ms=%s",
                        confidence,
                        result.media_ms,
                    )
                else:
                    ok, encoded = cv_module.imencode(".jpg", annotated)
                    if ok:
                        event_id = str(uuid4())
                        metadata = {
                            "event_id": event_id,
                            "confidence": str(confidence),
                            "elephants": json.dumps(elephants),
                            "detected_at": detected_at.astimezone(UTC).isoformat(),
                            "camera_source": config.camera_source,
                            "model_name": model_name,
                        }
                        if worker.submit(metadata, encoded.tobytes()):
                            accepted_mono = time.monotonic()
                            gate.mark(after_clock)
                            logger.info(
                                "elephant_detection confidence=%.3f event_id=%s",
                                confidence,
                                metadata["event_id"],
                            )
            if metrics_callback is not None:
                metrics_callback(
                    {
                        "media_ms": result.media_ms,
                        "obs_clock": obs_clock,
                        "inf_start_mono": inf_start,
                        "inf_end_mono": inf_end,
                        "confirmed": confirmed,
                        "event_id": event_id,
                        "accepted_mono": accepted_mono,
                    }
                )

            preview.latest = (time.monotonic(), annotated.copy() if window.enabled else annotated)
            if window.enabled:
                cv_module.putText(
                    annotated,
                    f"Suchana | threshold {threshold:.2f} | cooldown {cooldown}s | Q to exit",
                    (12, 28),
                    cv_module.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    2,
                )
                if window.show(annotated):
                    break
    except KeyboardInterrupt:
        logger.info("shutdown_requested")
    finally:
        preview.done.set()
        if source_open:
            source.release()
        window.close()
        if worker.is_alive():
            worker.stop()
        logger.info("detector_stopped")


def main():
    config = DetectorConfig()
    run_detector(config)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        main()
    except Exception as exc:
        logger.error("detector_failed type=%s message=%s", type(exc).__name__, exc)
        raise SystemExit(1) from None
