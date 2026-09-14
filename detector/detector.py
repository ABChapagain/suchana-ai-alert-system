"""Run from the monorepo root: python -m detector.detector."""

import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from detector.config import DetectorConfig
from detector.logic import EventGate, elephant_class_ids
from detector.worker import NetworkWorker

logger = logging.getLogger(__name__)


def main():
    import cv2
    from ultralytics import YOLO

    config = DetectorConfig()
    model_path, pretrained = config.model_path()
    logger.info(
        "detector_starting mode=%s",
        "pretrained-development" if pretrained else "configured-weights",
    )
    model = YOLO(model_path)
    ids = elephant_class_ids(model.names)
    model_name = (
        f"{Path(model_path).name} ({'pretrained COCO' if pretrained else 'configured weights'})"
    )
    logger.info("model_loaded name=%s elephant_class_ids=%s", model_name, ids)
    camera = cv2.VideoCapture(config.camera_index)
    worker = NetworkWorker(config, model_name)
    gate = EventGate()
    try:
        if not camera.isOpened():
            raise RuntimeError(
                "Cannot open webcam. Check CAMERA_INDEX and macOS camera permission."
            )
        logger.info("camera_opened index=%s", config.camera_index)
        worker.active = True
        worker.start()
        while True:
            ok, frame = camera.read()
            if not ok:
                raise RuntimeError("Webcam stopped returning frames")
            worker.last_frame = time.monotonic()
            threshold, cooldown = worker.settings
            results = model.predict(frame, classes=ids, conf=0.10, verbose=False)[0]
            annotated = results.plot()
            confidences = [float(box.conf[0]) for box in results.boxes if int(box.cls[0]) in ids]
            confidence = max(confidences, default=0.0)
            now = time.monotonic()
            if gate.eligible("elephant", confidence, threshold, cooldown, now):
                ok, encoded = cv2.imencode(".jpg", annotated)
                if ok:
                    metadata = {
                        "event_id": str(uuid4()),
                        "confidence": str(confidence),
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
        camera.release()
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
