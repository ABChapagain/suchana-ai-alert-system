# 07 — System Architecture

- **Detector Node (`detector/`):**
  - `OpenCVSource` (`detector/source.py`): abstracts `webcam`, `video`, and `rtsp` (credential-redacted via `redact_rtsp_url`).
  - `load_model` (`detector/models.py`): SHA256-verified YOLO11n loader (`elephant_v2` / `coco`), fail-closed.
  - `ConfirmationWindow` & `EventGate` (`detector/logic.py`): `3-of-5` confirmation (`0.5s` cadence, `5.0s` expiry) + monotonic cooldown.
  - `Outbox` & `SettingsCache` (`detector/storage.py`): SQLite durable event queue (`events.sqlite3`, `BEGIN IMMEDIATE`, JPEG BLOB) + atomic `fsync` settings cache (`settings.json`, `30m` offline freshness).
  - `NetworkWorker` (`detector/worker.py`) & `Preview` (`detector/preview.py`): POSIX-locked delivery worker, 5s heartbeat (`DetectorState` in `detector/state.py`), and optional JPEG preview transport.
- **Backend Server (`backend/app/`):**
  - Single-worker FastAPI + `UploadGuardMiddleware` (ASGI early auth & size check) + `SlidingWindowLimiter` (in-memory rate limits).
  - `AsyncMongoClient` (`database.py`) with 6 collections: `users`, `settings`, `detections`, `alerts`, `system`, `subscriptions`, `camera_audit`, `notification_jobs`.
  - `camera_policy.py`: timed pause (`15m` default, `60m` max), `maintenance_lock`, server-side auto-resume, legacy migration, and `camera_audit`.
  - `notifications.py`: `NotificationWorker` draining `db.notification_jobs` with `max_concurrency=5` and `max_redirects=0`.
  - `websocket/manager.py`: JWT-authenticated `/ws/alerts` live broadcast.
- **Web Frontend (`web/`):** Static ES modules (`app.js`, `monitor.js`, `api.js`, `push.js`, `sw.js`) + PWA manifest.
