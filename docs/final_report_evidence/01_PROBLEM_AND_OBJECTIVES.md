# 01 — Problem Statement and Objectives

- **Problem:** Human-elephant conflict in rural regions (such as Nepal) requires timely local awareness, yet naive single-frame camera detectors suffer from transient false positives, dropped alerts during network outages, silent camera/display crashes, and unauthenticated or unthrottled web endpoints.
- **Objectives:**
  1. Train and rigorously evaluate a custom YOLO11n elephant detector (`elephant_v1` -> `elephant_v2`) against the pretrained COCO YOLO11n baseline using leak-free grouped splits and wildlife hard negatives (`ml/DATA_PLAN.md`, `ml/results/V2_DATA_PLAN.md`).
  2. Prevent single-frame flicker and outage alert loss via `3-of-5` multi-frame confirmation, atomic cooldown, and a SQLite durable detector outbox (`detector/logic.py`, `detector/storage.py`).
  3. Provide reliable camera lifecycle management (headless isolation, webcam/video/RTSP inputs, 5s/15s heartbeat states, timed administrative pause with audit log, and 30-minute offline settings freshness) (`detector/detector.py`, `backend/app/services/camera_policy.py`).
  4. Deliver durable, SSRF-hardened, bounded-concurrency Web Push notifications (`db.notification_jobs`) alongside JWT/rate-limit/upload-guard security (`backend/app/services/notifications.py`, `backend/app/services/rate_limit.py`, `backend/app/services/upload_guard.py`).
  5. Evaluate the deployed system on continuous video (`ml/VIDEO_EVALUATION_PROTOCOL.md`, `ml/scripts/evaluate_video.py`).
