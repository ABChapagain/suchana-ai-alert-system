"""Run from the monorepo root: python -m detector.detector."""

import hashlib
import json
import logging
import time
from datetime import UTC, datetime
from uuid import uuid4

from detector.config import DetectorConfig
from detector.logic import ConfirmationWindow, EventGate
from detector.models import load_model
from detector.preview import Preview
from detector.worker import NetworkWorker

logger = logging.getLogger(__name__)


def main():
    import cv2

    config = DetectorConfig()
    model_name = f'{config.model_profile} YOLO11n; {config.confirmation_hits}/{config.confirmation_window} observations; age={config.confirmation_max_age_seconds}s'
    try:
        model, ids, checksum = load_model(config)
    except Exception:
        from detector.api_client import ApiClient
        client = ApiClient(config)
        try:
            client.heartbeat(False, f'{config.model_profile}: model load failed', config.camera_source)
        except Exception:
            logger.warning('Unable to report inactive status; backend heartbeat expiry applies')
        finally:
            client.close()
        raise
    logger.info('model_loaded profile=%s sha256=%s classes=%s imgsz=640', config.model_profile, checksum, ids)
    camera = None
    worker = NetworkWorker(config, model_name)
    preview = Preview(config)
    preview.cache = getattr(worker, "cache", None)
    gate = EventGate()
    confirmation = ConfirmationWindow(config.confirmation_hits, config.confirmation_window, config.confirmation_max_age_seconds, config.observation_interval_seconds)
    previous_capture = None
    next_observation = 0.0
    try:
        worker.start()
        preview.start()
        while True:
            if time.monotonic() >= preview.enabled_until:
                confirmation.reset()
                previous_capture = None
                if camera is not None:
                    camera.release()
                    camera = None
                    preview.latest = None
                    worker.active = False
                    if config.show_preview:
                        cv2.destroyAllWindows()
                    logger.info("camera_released")
                time.sleep(0.1)
                continue
            if camera is None:
                camera = cv2.VideoCapture(config.camera_index)
            ok, frame = camera.read()
            if not ok:
                confirmation.reset()
                previous_capture = None
                camera.release()
                camera = None
                preview.latest = None
                worker.active = False
                logger.warning("Camera unavailable. Retrying.")
                time.sleep(2)
                continue
            if not worker.active:
                logger.info("camera_opened index=%s", config.camera_index)
            worker.active = True
            worker.last_frame = time.monotonic()
            threshold, cooldown = worker.settings
            captured_at = time.monotonic()
            if captured_at < next_observation:
                time.sleep(0.005)
                continue
            next_observation = captured_at + config.observation_interval_seconds
            # Identical capture bytes are conservatively not independent evidence.
            frame_id = hashlib.sha256(frame.tobytes()).digest()
            if frame_id == previous_capture:
                confirmation.observe(frame_id, False, captured_at, (threshold, cooldown))
                continue
            previous_capture = frame_id
            results = model.predict(frame, classes=ids, conf=threshold, imgsz=640, verbose=False)[0]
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
                cv2.rectangle(annotated, (x, y), (right, bottom), color, 3)
                cv2.putText(
                    annotated,
                    f"#{len(elephants)} Elephant {confidence:.1%}",
                    (x, max(24, y - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    color,
                    2,
                )
            cv2.putText(
                annotated,
                f"Elephants: {len(elephants)}",
                (12, 62),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (65, 215, 255),
                2,
            )
            confidence = max((item["confidence"] for item in elephants), default=0.0)
            now = time.monotonic()
            confirmed = confirmation.observe(frame_id, bool(elephants), captured_at, (threshold, cooldown))
            # An observation that became stale during inference cannot create an event.
            if confirmed and now - captured_at < config.confirmation_max_age_seconds and gate.eligible("elephant", confidence, threshold, cooldown, now):
                ok, encoded = cv2.imencode(".jpg", annotated)
                if ok:
                    metadata = {
                        "event_id": str(uuid4()),
                        "confidence": str(confidence),
                        "elephants": json.dumps(elephants),
                        "detected_at": datetime.now(UTC).isoformat(),
                        "camera_source": config.camera_source,
                        "model_name": model_name,
                    }
                    if worker.submit(metadata, encoded.tobytes()):
                        gate.mark(now)
                        logger.info(
                            "elephant_detection confidence=%.3f event_id=%s",
                            confidence,
                            metadata["event_id"],
                        )
            preview.latest = (now, annotated.copy() if config.show_preview else annotated)
            if config.show_preview:
                cv2.putText(
                    annotated,
                    f"Suchana | threshold {threshold:.2f} | cooldown {cooldown}s | Q to exit",
                    (12, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    2,
                )
                cv2.imshow("Suchana - Elephant monitoring", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        logger.info("shutdown_requested")
    finally:
        preview.done.set()
        if camera is not None:
            camera.release()
        if config.show_preview:
            cv2.destroyAllWindows()
        if worker.is_alive():
            worker.stop()
        logger.info("detector_stopped")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        main()
    except Exception as exc:
        logger.error("detector_failed type=%s message=%s", type(exc).__name__, exc)
        raise SystemExit(1) from None
