# 00 — Project Overview

- **Title:** Suchana: AI-Based Elephant Detection and Real-Time Alert System Using Computer Vision
- **Context:** MCA academic prototype (not a certified standalone wildlife life-safety system).
- **Selected Model:** `elephant_v2` (YOLO11n fine-tuned, single class `0: elephant`, `imgsz=640`, `conf=0.35`, SHA256 `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`, source: `ml/models/elephant_v2/weights/best.pt`).
- **Core Pipeline:** OpenCV capture (`webcam` / `video` / `rtsp`) -> YOLO11n inference -> `3-of-5` timed confirmation (`0.5s` cadence, `5.0s` expiry) -> atomic `30s` cooldown + SQLite durable `Outbox` (`detector/runtime/events.sqlite3`) -> FastAPI + MongoDB (`db.detections`, `db.alerts`, `db.notification_jobs`) -> WebSocket `/ws/alerts` + bounded concurrent Web Push (`NotificationWorker`) -> Progressive Web App dashboard (`web/`).
- **Primary Sources:** `README.md`, `REVISION_PROGRESS.md`, `docs/architecture.md`, `docs/TRACEABILITY.md`.
