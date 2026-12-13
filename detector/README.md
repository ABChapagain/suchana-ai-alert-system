# Suchana laptop detector

Run from the **repository root**, not from inside this directory:

```sh
detector/.venv/bin/python -m detector.detector
```

Use the root setup to install dependencies and generate `.env`. The current machine has a working Python 3.12 environment. YOLO runs on the laptop CPU by default; a compatible GPU can be added later after measuring hardware behavior.

`config.py` loads environment values and resolves weights relative to this directory. Missing `model/best.pt` falls back to official pretrained `model/yolo11n.pt` only when `ALLOW_PRETRAINED_FALLBACK=true`. This is development inference, not a custom-trained model. An existing configured file must load successfully and have an `elephant` class; invalid files are not silently replaced. `logic.py` resolves names instead of hard-coding COCO IDs.

`detector.py` captures frames, filters/plots elephant boxes, applies current threshold and monotonic cooldown, then JPEG-encodes an alert image. `worker.py` performs settings refresh, heartbeat and uploads on a separate thread. A pending event retains its UUID across retries; the server returns the existing record for the same event ID. Repeated frames are suppressed locally and the backend enforces a camera-specific cooldown too.

Configuration defaults: webcam 0, confidence 0.60, cooldown 30 seconds, heartbeat every 10 seconds, settings refresh every 15 seconds. Values come from the backend when reachable, with local/last-known fallback. Frames still run during cooldown and network outages. Q exits the preview; Ctrl+C stops headless mode. Camera and OpenCV resources are released in `finally`.

The network queue is bounded (one queued event plus one in-flight event); it is not a durable offline buffer. Retryable failures are attempted up to five times with exponential backoff, then logged as unconfirmed/dropped. HTTP 4xx responses, including server cooldown, are not retried unchanged. Failed events can be lost on shutdown. The database remains the authoritative record of successfully stored alerts. The latest frame must be recent for heartbeat monitoring status to remain active; no heartbeat for 45 seconds means offline.

Tests need no camera or model: `backend/.venv/bin/pytest detector/tests -q`. `backend/.venv` includes httpx/Pydantic for these pure tests. Actual inference and camera checks are recorded separately in `PROGRESS.md`. See [ML workflow](../ml/README.md) for custom integration.
