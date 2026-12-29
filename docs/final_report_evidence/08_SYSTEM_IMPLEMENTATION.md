# 08 — System Implementation

- **Detector Entry Point (`detector/detector.py`):** `run_detector` initializes model, `NetworkWorker`, `Preview`, `OpenCVSource`, and `_PreviewWindow` (headless-safe GUI wrapper). Paused state releases `OpenCVSource`, resets `ConfirmationWindow`, and sleeps `0.2s` without stopping `NetworkWorker`. Reconnects use bounded exponential backoff (`1.0s` to `30.0s`).
- **Backend Routes (`backend/app/routes/`):**
  - `auth.py`: `POST /api/v1/auth/login` (Argon2 + HS256 JWT `60m` default + rate limit), `GET /api/v1/auth/me`.
  - `camera.py`: `POST /api/v1/camera/pause`, `POST /api/v1/camera/resume`, `POST /api/v1/camera/maintenance`, `PATCH /api/v1/camera`, `GET /api/v1/camera/audit`, `GET /api/v1/camera/frame`, `POST /api/v1/detector/preview`.
  - `system.py`: `GET/PATCH /api/v1/settings`, `GET /api/v1/detector/settings`, `POST /api/v1/detector/heartbeat`, `GET /api/v1/system/status`, `GET /api/v1/dashboard/summary`.
  - `detections.py` & `alerts.py`: `POST /api/v1/detector/detections`, `GET/DELETE /api/v1/detections`, `GET /api/v1/media/{filename}`, `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{id}/acknowledge`.
  - `push.py`: `GET /api/v1/push/key`, `PUT /api/v1/push/subscription`, `DELETE /api/v1/push/subscription/{id}`.
  - `realtime.py`: `WS /ws/alerts`.
