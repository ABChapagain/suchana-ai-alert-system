# Suchana — Consolidated Final Academic Evidence

---

# 00 — Project Overview

- **Title:** Suchana: AI-Based Elephant Detection and Real-Time Alert System Using Computer Vision
- **Context:** MCA academic prototype (not a certified standalone wildlife life-safety system).
- **Selected Model:** `elephant_v2` (YOLO11n fine-tuned, single class `0: elephant`, `imgsz=640`, `conf=0.35`, SHA256 `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`, source: `ml/models/elephant_v2/weights/best.pt`).
- **Core Pipeline:** OpenCV capture (`webcam` / `video` / `rtsp`) -> YOLO11n inference -> `3-of-5` timed confirmation (`0.5s` cadence, `5.0s` expiry) -> atomic `30s` cooldown + SQLite durable `Outbox` (`detector/runtime/events.sqlite3`) -> FastAPI + MongoDB (`db.detections`, `db.alerts`, `db.notification_jobs`) -> WebSocket `/ws/alerts` + bounded concurrent Web Push (`NotificationWorker`) -> Progressive Web App dashboard (`web/`).
- **Primary Sources:** `README.md`, `REVISION_PROGRESS.md`, `docs/architecture.md`, `docs/TRACEABILITY.md`.

---

# 01 — Problem Statement and Objectives

- **Problem:** Human-elephant conflict in rural regions (such as Nepal) requires timely local awareness, yet naive single-frame camera detectors suffer from transient false positives, dropped alerts during network outages, silent camera/display crashes, and unauthenticated or unthrottled web endpoints.
- **Objectives:**
  1. Train and rigorously evaluate a custom YOLO11n elephant detector (`elephant_v1` -> `elephant_v2`) against the pretrained COCO YOLO11n baseline using leak-free grouped splits and wildlife hard negatives (`ml/DATA_PLAN.md`, `ml/results/V2_DATA_PLAN.md`).
  2. Prevent single-frame flicker and outage alert loss via `3-of-5` multi-frame confirmation, atomic cooldown, and a SQLite durable detector outbox (`detector/logic.py`, `detector/storage.py`).
  3. Provide reliable camera lifecycle management (headless isolation, webcam/video/RTSP inputs, 5s/15s heartbeat states, timed administrative pause with audit log, and 30-minute offline settings freshness) (`detector/detector.py`, `backend/app/services/camera_policy.py`).
  4. Deliver durable, SSRF-hardened, bounded-concurrency Web Push notifications (`db.notification_jobs`) alongside JWT/rate-limit/upload-guard security (`backend/app/services/notifications.py`, `backend/app/services/rate_limit.py`, `backend/app/services/upload_guard.py`).
  5. Evaluate the deployed system on continuous video (`ml/VIDEO_EVALUATION_PROTOCOL.md`, `ml/scripts/evaluate_video.py`).

---

# 02 — Requirements and Scope

- **Functional Scope:**
  - Single-class elephant detection (`0: elephant`) with explicit `coco` baseline mode (`20: elephant`) and fail-closed SHA256 verification (`detector/models.py`).
  - Input sources: local webcam (`SOURCE_TYPE=webcam`), recorded video (`SOURCE_TYPE=video`), and RTSP stream (`SOURCE_TYPE=rtsp` with credential redaction) (`detector/source.py`, `detector/config.py`).
  - Admin web dashboard (`web/index.html`, `web/app.js`, `web/monitor.js`, `web/push.js`, `web/sw.js`) for live preview, timed pause/resume, detection history, alert acknowledgement, and Web Push subscription.
- **Non-Functional & Deployment Scope:**
  - Single FastAPI Uvicorn worker (`--workers 1`) with standalone MongoDB (`backend/README.md`).
  - Single POSIX-locked delivery worker per SQLite queue on macOS/Linux (`detector/worker.py`).
  - **Out of Scope / Explicit Non-Goals:** Multi-worker distributed rate limiting or distributed cooldown, MongoDB replica-set transactions, automated model retraining in CI, and life-safety certification.

---

# 03 — Dataset and Preparation

## Still-Image Datasets (`elephant_v1` and `elephant_v2_r1`)
- **Roboflow Sources (CC BY 4.0):** `elephant-detection-cxnt1-s0fqn` (`3,280` images), `elephants-0e4tp-vdnfo` (`348` images), `elephant-in-night-uebd3` (`85` images); total `3,713` raw images (`ml/results/DATASET_INSPECTION.md`).
- **WCS Camera Traps (LILA BC, CDLA-Permissive):** Used for disjoint external holdouts and `v2` wildlife hard negatives (`bos taurus`, `syncerus caffer`, `taurotragus oryx`, `oryx`, `rhino`, `empty`) (`ml/results/WCS_TESTSET_PLAN.md`, `ml/results/V2_DATA_PLAN.md`).
- **Leakage & Quality Fixes (`v1` -> `v2_r1`):**
  - Converted `65` polygon annotations to enclosing YOLO boxes; clipped `38` `<=0.1px` boundary overruns (`ml/scripts/curate_dataset.py`).
  - Subsampled `984`-frame broadcast sequence `1-in-8` (`123` kept, `861` excluded); quarantined `40` cross-split uncertain pairs (`ml/scripts/build_v2_dataset.py`).
  - Human review (`79` records) excluded `15` train/val images across `4` related groups, removed `1` mislabelled zebra image from holdout, and added `8` human-annotated WCS Asian elephant images (`ml/results/v2_r1/summary.json`).
  - **Frozen `elephant_v2_r1` counts:** `train=2,971` (`1,906` pos / `1,065` neg, `3,068` boxes), `val=697` (`498` pos / `199` neg, `1,226` boxes), `fresh test=390` (`107` pos / `283` neg, `141` boxes), plus `historical v1 test=611` (`293` pos / `318` neg). Zero location/sequence overlap across splits.

## Continuous-Video Exploratory Dataset (`ml/data/video/`)
- **Raw inventory:** `8` clips (`158.343s`), inspected via `ml/scripts/prepare_video_manifest.py`.
- **Eligible frozen set (`ml/data/video/manifests/video_manifest_frozen.csv`):** `7` Pexels clips (`138.743s` total, `34.913s` positive, `101.142s` negative, `2.688s` ignored black tail in `african_day_001`).
- **Excluded:** `asian_night_001.mp4` (`19.6s`, unresolved `app.ytsave.to` provenance/licence and compiled time-lapse cuts).
- **Annotations:** `3` GT events, `1` ignored interval, `ai_assisted_unverified` (`ml/data/video/annotations/event_annotations_frozen.csv`).

---

# 04 — Machine Learning Methodology

- **Base Architecture:** Ultralytics YOLO11n (`yolo11n.pt`, SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`), `imgsz=640`, `NMS IoU=0.70`, `max_det=300`.
- **Training Hyperparameters (`v1` & `v2`, Google Colab Tesla T4):** `epochs=100`, `patience=20`, `batch=16`, `optimizer=auto`, `cos_lr=True`, `hsv_v=0.4`, `fliplr=0.5`, `flipud=0.0`, `mosaic=0.8`, `close_mosaic=10`, `seed=42`, `deterministic=True`, `amp=True` (`ml/notebooks/train_suchana_elephant_v2.ipynb`, `ml/models/elephant_v2/args.yaml`).
- **Class Mapping:** Custom models (`elephant_v1`, `elephant_v2`) map `{0: "elephant"}`; COCO baseline maps class `20: "elephant"` out of 80 classes (`detector/models.py`).
- **Operating Threshold Selection:** Common validation grid `0.10..0.50` (step `0.05`) maximizing F1 on frozen validation (`n=697` for `v2_r1`) selected `conf=0.35` for COCO and `elephant_v2`, and `conf=0.50` for `elephant_v1` (`ml/scripts/evaluate_three_models.py`).
- **Temporal Confirmation (`detector/logic.py`):** `ConfirmationWindow` requires `3` positive observations among the latest `5` distinct observations (`0.5s` minimum interval, `5.0s` max observation age), followed by `EventGate` (`30s` monotonic + SQLite-persisted cooldown).

---

# 05 — Model Training Results

## Elephant v1 (`ml/models/elephant_v1/MODEL_CARD.md`)
- **Weights SHA256:** `3aa6e702e3c5ea248d7ea177f0cba2baffe0400350267ce92029ed75cd8d7bc6` (`5,454,874` bytes).
- **Training Run:** Completed `95/100` epochs on Colab Tesla T4 (`5,562.89 s`), early stopping (`patience=20`), best epoch `75`.
- **Internal Roboflow `val` (`n=559`, `1,265` instances):** Precision `0.8468`, Recall `0.7549`, mAP@0.5 `0.8266`, mAP@0.5:0.95 `0.4512`.

## Elephant v2 (`ml/models/elephant_v2/MODEL_CARD.md`)
- **Weights SHA256:** `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`.
- **Training Run:** Completed `88/100` epochs on Colab Tesla T4 (`5,246.39 s` CSV elapsed; `5,287.07 s` user-reported wall time), Python `3.13.18`, Torch `2.14.1+cu130`, Ultralytics `8.4.151`, best epoch `68`.
- **Internal `v2_r1` `val` (`n=697`):** Best-epoch CSV Precision `0.8124`, Recall `0.7419`, mAP@0.5 `0.8080`, mAP@0.5:0.95 `0.4499` (archived post-training validation: Precision `0.8057`, Recall `0.7474`, mAP@0.5 `0.8077`, mAP@0.5:0.95 `0.4506`).

> [!NOTE]
> Internal validation metrics reflect Roboflow/WCS validation splits and are strictly separate from external holdout and continuous-video metrics.

---

# 06 — Model Evaluation Results (Still-Image Benchmarks)

All matched three-model comparisons (`ml/results/comparison_v2/COMPARISON.md`) ran with `imgsz=640`, `NMS IoU=0.70`, `match IoU=0.50`, `max_det=300`, single-image batches, and AP computed from `conf=0.001`.

## Fresh Holdout (`elephant_v2_r1` test, `n=390`, `107` pos / `283` neg, `141` GT boxes)
| Model | Conf | Precision | Recall | F1 | mAP@0.5 | mAP@0.5:0.95 | Neg FPR |
|---|---:|---:|---:|---:|---:|---:|---:|
| COCO YOLO11n | `0.35` | `0.6241` | `0.5887` | `0.6058` | `0.5624` | `0.4563` | `0.1201` (`34/283`) |
| `elephant_v1` | `0.35` | `0.3185` | `0.5603` | `0.4062` | `0.3619` | `0.2485` | `0.3993` (`113/283`) |
| `elephant_v1` | `0.50` | `0.3503` | `0.4894` | `0.4083` | `0.3619` | `0.2485` | `0.3428` (`97/283`) |
| **`elephant_v2`** | **`0.35`** | **`0.7143`** | **`0.6028`** | **`0.6538`** | **`0.6693`** | **`0.4993`** | **`0.0671`** (`19/283`) |

- **Fresh Subgroups (`conf=0.35`):** Asian (`n=8`, `8` boxes): `v2` recall `0.5000` (`4/8`) vs COCO `0.2500` (`2/8`); African (`n=99`, `133` boxes): both `0.6090` (`81/133`); Empty (`n=149`): `v2` FPR `0.0134` (`2/149`) vs COCO `0.0000`; Cattle (`n=58`): `v2` FPR `0.1379` (`8/58`); Buffalo (`n=50`): `v2` FPR `0.1800` (`9/50`). Sequence-level recall (`99` seq): `v2` `0.7172` (`71/99`) vs COCO `0.6162` (`61/99`).

## Historical Benchmark (`elephant_v1` test, `n=611`, `293` pos / `318` neg, `368` GT boxes)
- Matched rerun (`ml/results/comparison_v2/historical/`): COCO (`0.35`) `P=0.7643, R=0.3261, F1=0.4571, mAP50=0.4258, Neg FPR=0.0692` (`22/318`); `v1` (`0.50`) `P=0.5066, R=0.3152, F1=0.3886, mAP50=0.3299, Neg FPR=0.2547`; `v2` (`0.35`) `P=0.7759, R=0.4891, F1=0.6000, mAP50=0.6033, Neg FPR=0.0472` (`15/318`).
- Original single-run baseline (`ml/results/baseline/`, `n=611`): COCO (`0.35`) `P=0.7682, R=0.3152, mAP50=0.4095, Neg FPR=0.0660` (`21/318`).
- **Model Selection Justification:** `elephant_v2` (`0.35`) outperformed both COCO and `elephant_v1` on the fresh `390`-image holdout and historical `611`-image benchmark, motivating its selection for the prototype detector (`d1196f7`).

---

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

---

# 08 — System Implementation

- **Detector Entry Point (`detector/detector.py`):** `run_detector` initializes model, `NetworkWorker`, `Preview`, `OpenCVSource`, and `_PreviewWindow` (headless-safe GUI wrapper). Paused state releases `OpenCVSource`, resets `ConfirmationWindow`, and sleeps `0.2s` without stopping `NetworkWorker`. Reconnects use bounded exponential backoff (`1.0s` to `30.0s`).
- **Backend Routes (`backend/app/routes/`):**
  - `auth.py`: `POST /api/v1/auth/login` (Argon2 + HS256 JWT `60m` default + rate limit), `GET /api/v1/auth/me`.
  - `camera.py`: `POST /api/v1/camera/pause`, `POST /api/v1/camera/resume`, `POST /api/v1/camera/maintenance`, `PATCH /api/v1/camera`, `GET /api/v1/camera/audit`, `GET /api/v1/camera/frame`, `POST /api/v1/detector/preview`.
  - `system.py`: `GET/PATCH /api/v1/settings`, `GET /api/v1/detector/settings`, `POST /api/v1/detector/heartbeat`, `GET /api/v1/system/status`, `GET /api/v1/dashboard/summary`.
  - `detections.py` & `alerts.py`: `POST /api/v1/detector/detections`, `GET/DELETE /api/v1/detections`, `GET /api/v1/media/{filename}`, `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{id}/acknowledge`.
  - `push.py`: `GET /api/v1/push/key`, `PUT /api/v1/push/subscription`, `DELETE /api/v1/push/subscription/{id}`.
  - `realtime.py`: `WS /ws/alerts`.

---

# 09 — Security and Reliability

- **Authentication & JWT (`backend/app/auth/security.py`, `backend/app/config.py`):** Argon2 password hashing (`DUMMY_HASH` timing-equalization), HS256 JWT (`60m` default lifetime, `iss="suchana"`, `aud="suchana-app"`, `role == "admin"` check), and constant-time `X-Detector-Key` comparison (`secrets.compare_digest`).
- **Rate Limiting (`backend/app/services/rate_limit.py`):** Bounded in-memory `SlidingWindowLimiter` (`max_keys=10000`): `5/60s` failed logins per client IP and normalized email (`429` + `Retry-After`), `30/60s` admin writes, `60/60s` detection uploads. `X-Forwarded-For` ignored unless `client.host` is in `TRUSTED_PROXY_IPS`.
- **Early Upload Guard (`backend/app/services/upload_guard.py`, `images.py`):** ASGI middleware rejects unauthenticated (`401`) and oversized (`413`, `5 MiB + 256 KiB` multipart overhead) `POST /api/v1/detector/detections` and `/detector/preview` before multipart buffering. `images.py` normalizes JPEG/PNG and enforces `<= 16,000,000` pixels (`415`).
- **Push Endpoint SSRF & Limits (`backend/app/routes/push.py`):** HTTPS-only, no credentials/ports/fragments/IP literals, allowlisted hosts (`fcm.googleapis.com`, `updates.push.services.mozilla.com`, `push.services.mozilla.com`, `web.push.apple.com`, `^[a-z0-9-]{1,32}\.notify\.windows\.com$`), `max_redirects=0` in `NotificationWorker`, `MAX_SUBSCRIPTIONS_PER_USER=5`, cross-account hijack protection (`409`).
- **Durability & Crash Recovery:** Detector `Outbox` (`events.sqlite3`, `PRAGMA synchronous=FULL`), backend `unique(event_id)` + `unique(detection_id)` + `unique(event_id, subscription_id)`, autonomous `reconcile_missing_jobs`, and `30m` offline `SettingsCache` freshness with conservative backward clock-jump (`>60s`) expiry.

---

# 10 — Continuous-Video Evaluation

- **Protocol & Frozen Dataset:** `ml/VIDEO_EVALUATION_PROTOCOL.md`, `ml/data/video/manifests/video_manifest_frozen.csv` (`9a11193c...`), `ml/data/video/annotations/event_annotations_frozen.csv` (`2a5a435d...`). `7` eligible Pexels clips (`138.743s` total, `34.913s` positive, `101.142s` negative, `2.688s` ignored); `3` GT events (`ai_assisted_unverified`); `asian_night_001` excluded.
- **Offline Media-Time Results (`ml/results/video_evaluation/overall_comparison.csv`):**
  - **E1 (COCO `0.35`, `3/5`):** Matched `3/3`, Recall `1.0000` (Wilson `[0.4385, 1.0]`, Clopper-Pearson `[0.2924, 1.0]`), Precision `0.7500`, F1 `0.8571`, FA `1` (`wildlife_001`), FA/hr `35.59` (Exact Poisson 95% CI `[0.9011, 198.3144]`), Mean Latency `1.014s`.
  - **E2 (v1 `0.50`, `3/5`) & E3 (v1 `0.35`, `3/5`):** Matched `3/3`, Precision `0.5000`, F1 `0.6667`, FA `3` (`buffalo_001`, `cattle_001`, `wildlife_001`), FA/hr `106.78` (`[22.0207, 312.0581]`), Mean Latency `1.014s`.
  - **E4 (v2 `0.35`, `3/5`):** Matched `3/3`, Precision `0.5000`, F1 `0.6667`, FA `3` (`buffalo_001`, `empty_001` at `9.009s`, `wildlife_001`; `0` on `cattle_001`), FA/hr `106.78` (`[22.0207, 312.0581]`), Mean Latency `1.014s`.
  - **E5 (v2 `0.35`, `1/1`):** Identical counts to **E4** (`3/3` matched, `3` FA), `0.000s` confirmation latency.
- **Strict Matching Sensitivity (`0.0s` vs `5.0s`):** Identical across `E1`–`E5` (`strict_sensitivity_comparison.csv`).
- **Key Finding:** While `elephant_v2` improved the `390`-image holdout over COCO, it did **not** outperform COCO on this small `7`-clip exploratory video set (`3` vs `1` FA).

---

# 11 — System Performance

- **Real-Time Paced Video Playback (`ml/results/video_evaluation/realtime_performance.json`):**
  - Environment: `macOS-26.4.1-arm64`, Python `3.12.14`, PyTorch `2.14.0`, Ultralytics `8.4.151`, `mps`, `imgsz=640`, `elephant_v2`.
  - Throughput: `3,873` frames across `138.743s` source video in `139.019s` wall time (`27.86` processing FPS, `267` inference observations at `0.5s` cadence).
  - Inference latency (`n=267`): `min=18.669 ms`, `median=22.224 ms`, `mean=26.628 ms`, `max=674.462 ms` (warm-up).
  - End-to-end frame processing (`n=267`): `min=36.512 ms`, `median=69.071 ms`, `mean=71.675 ms`, `max=731.459 ms`.
- **Controlled End-to-End Pipeline (`ml/results/video_evaluation/e2e_experiment_summary.json`):**
  - Video `asian_day_002.mp4` -> `Outbox` -> FastAPI -> `mongod` -> `NotificationWorker` -> mocked `webpush`: `1` event accepted (`bd51db95-d863-41bd-96c6-0eceb77d44f8`), `1` detection, `1` alert, `1` notification job (`alert_to_job_ms = 0.0 ms`), `1` mocked Push completed (`job_to_mocked_push_ms = 8.0 ms`), `0` pending/rejected.
- **Note:** Mocked Push acceptance latency measures local HTTP/worker dispatch only, not real-world carrier delivery or human notification display.

---

# 12 — Software Testing

- **Test Suite Progression:**
  - Phase 0 baseline: `31 passed`
  - Phase 2–3 data/manifest/curation: `87` -> `134` -> `153 passed`
  - Phase 2–3 detector reliability & `v2` integration: `171` -> `183 passed`
  - Phase 4 camera lifecycle, timed pause, freshness & video/RTSP: `196 passed`
  - Phase 5–6A durable notifications, SSRF, rate limit, ASGI upload guard & video harness: `204` -> `208 passed`
  - Phase 6B–7 final suite (with exact CI tests): **`211 passed`**, `0 failed`, `0 skipped` (`backend/.venv/bin/python -m pytest -q`).
- **Suites Covered:** `backend/tests/` (API, failures, delivery reliability, Web Push, Phase 4 policy, Phase 5 security, Playwright Chrome `test_browser`), `detector/tests/` (logic, API client, `v2` integration, reliability, Phase 4 lifecycle), `ml/tests/` (manifest, dataset validation, curation, inspection, train script, reviewer, `v2` prep/posttraining, video evaluation & CIs).
- **Static & Preservation Checks:** `ruff check .` (`All checks passed!`), `node --check` on all 5 JS files (`web/app.js`, `monitor.js`, `api.js`, `push.js`, `sw.js`), `git diff --check`, and `ml/scripts/verify_preservation.py` (`2` weights, `12` manifests, `6` artifacts, `4,058` labels, `4,058` images, `0` failures).

---

# 13 — Limitations and Future Work

1. **No Nepal Field Footage:** Training/still-image evaluation used Roboflow and WCS (Indonesia/Kenya/Tanzania); exploratory video used Pexels stock clips.
2. **No Eligible Low-Light / IR Video:** `asian_night_001.mp4` was excluded due to unresolved `app.ytsave.to` provenance/licence and compiled scene cuts.
3. **Small Exploratory Video Sample:** Only `7` clips (`138.743s` total, `3` positive events starting at `t=0.0s`, `101.142s` negative exposure, `6/7` clips `<30s`), with `ai_assisted_unverified` annotations.
4. **Persistent False Positives:** `elephant_v2` misclassified water buffalo (`buffalo_001`), rhinoceroses (`wildlife_001`), and one forest-path sequence (`empty_001`) across consecutive frames.
5. **Unverified External Hardware/Browser Targets:** Physical Mac webcam, live RTSP camera, real Microsoft Edge Push subscription, live Push carrier delivery, and GitHub-hosted CI execution were not run in this environment.
6. **Single-Worker Architecture:** Rate limiting, cross-event cooldown, and POSIX queue locks target single-host/single-worker deployment (`--workers 1`).
7. **Prototype Status:** Suchana is an MCA academic prototype, **not** a certified standalone wildlife safety system.
8. **Future Work:** Collect licensed Nepal camera-trap/CCTV day+night video, human-verify annotations, expand hard-negative training on water buffalo/rhino, and run hosted CI + real Edge/RTSP field trials.

---

# 14 — Teacher Feedback Traceability

Complete 26-item matrix maintained in `docs/TRACEABILITY.md`:
- **Verified (21 items):** #1 Data plan, #2 Manifest/stats, #3 Dataset integrity/leakage, #4 Protocols, #5 Baselines & video eval, #6 Custom training, #7 Model cards & weights, #8 Explicit model selection, #10 Atomic cooldown, #11 SQLite durable outbox, #12 Offline settings freshness, #13 Headless GUI isolation, #14 Heartbeat & 6 states, #15 Timed pause & audit, #18 Push cap & ownership, #19 Durable notification outbox & concurrent dispatch, #20 Login/route rate limiting, #21 Early ASGI upload guard, #22 60m JWT lifetime, #24 Regression suite (211 tests), #25 Documentation, #26 Small local commits.
- **Implemented but Partially Verified (4 items):**
  - #9 `3-of-5` confirmation: verified in unit tests and exploratory video, but `3` persistent false alarms on the `7`-clip set matched `1-of-1`; needs longer field video.
  - #16 Video/RTSP sources: video verified on synthetic + real `.mp4`; physical webcam & live RTSP untested here.
  - #17 Edge Web Push: `Uint8Array` + `*.notify.windows.com` + Playwright Chrome verified; real Microsoft Edge browser untested on macOS.
  - #23 GitHub Actions CI: `.github/workflows/ci.yml` validated locally (`yaml.safe_load` + local pytest/Ruff); not yet run on GitHub-hosted runners.
- **Unverified / Deferred:** None of the core prototype requirements are left unimplemented; field deployment validation remains future work.

---

# 15 — Installation and User Guide

## Setup & Model Restoration (Tested)
```sh
python3.12 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt -r backend/requirements-dev.txt
python3.12 -m venv detector/.venv && detector/.venv/bin/pip install -r detector/requirements.txt
backend/.venv/bin/python scripts/setup_local.py
detector/.venv/bin/python -m detector.restore_model ml/models/elephant_v2/suchana_elephant_v2_training_results.zip
```
*(Note: Keep `backend/.env` and `detector/.env` private; never commit real `JWT_SECRET` or `DETECTOR_API_KEY`.)*

## Running the System
- **MongoDB & Admin:** Start local `mongod`, then `(cd backend && .venv/bin/python -m scripts.create_admin)` (tested).
- **Backend (`--workers 1` required):** `(cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1)` (tested).
- **Dashboard:** Open `http://127.0.0.1:8000` (tested via Playwright Chrome).
- **Webcam Detector (Hardware instruction — requires physical webcam):** `SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector`
- **Headless Mode (Tested with mocked/video sources):** `SHOW_PREVIEW=false SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector`
- **Recorded-Video Demo (Tested):** `SHOW_PREVIEW=false SOURCE_TYPE=video VIDEO_PATH=ml/data/video/raw/asian_day_002.mp4 VIDEO_REALTIME=false ALLOW_VIDEO_ALERTS=false detector/.venv/bin/python -m detector.detector`

## Verification & Evaluation Reproduction (Tested)
- **Full test suite:** `backend/.venv/bin/python -m pytest -q`
- **Lint & JS checks:** `backend/.venv/bin/ruff check . && node --check web/app.js web/monitor.js web/api.js web/push.js web/sw.js`
- **Preservation check:** `backend/.venv/bin/python ml/scripts/verify_preservation.py --json`
- **Still-image evaluation:** `detector/.venv/bin/python -m ml.scripts.evaluate_three_models --benchmark fresh --v2-weights ml/models/elephant_v2/weights/best.pt --out-dir ml/results/comparison_v2/fresh`
- **Video evaluation:** `YOLO_CONFIG_DIR=/tmp/ultralytics detector/.venv/bin/python -m ml.scripts.evaluate_video --manifest ml/data/video/manifests/video_manifest_frozen.csv --annotations ml/data/video/annotations/event_annotations_frozen.csv --out-dir ml/results/video_evaluation/elephant_v2_confirmed_035 --profile elephant_v2 --conf 0.35`

---

# 16 — References and Data Provenance (APA 7 Candidates)

> [!NOTE]
> Incomplete bibliographic fields (e.g. exact release dates or DOIs not verified in this offline environment) are marked `[date/DOI unverified]` rather than invented.

## Software & Standards
- **Ultralytics YOLO11:** Jocher, G., Qiu, J., & Chaurasia, A. `[year unverified]`. *Ultralytics YOLO* (Version 8.4.151) [Computer software]. AGPL-3.0. https://github.com/ultralytics/ultralytics
- **PyTorch:** Paszke, A., et al. (2019). PyTorch: An imperative style, high-performance deep learning library. *NeurIPS* (Version 2.14.0 used). https://pytorch.org/
- **OpenCV:** Bradski, G. (2000). The OpenCV Library. *Dr. Dobb's Journal of Software Tools*. https://opencv.org/
- **FastAPI:** Ramírez, S. `[year unverified]`. *FastAPI* [Computer software]. https://fastapi.tiangolo.com/
- **MongoDB:** MongoDB Inc. `[year unverified]`. *MongoDB* (Version 7 / PyMongo AsyncMongoClient) [Computer software]. https://www.mongodb.com/docs/
- **SQLite:** Hipp, D. R. `[year unverified]`. *SQLite* [Computer software]. https://www.sqlite.org/
- **WebSocket Protocol:** Fette, I., & Melnikov, A. (2011). *The WebSocket Protocol* (RFC 6455). IETF. https://datatracker.ietf.org/doc/html/rfc6455
- **Web Push & VAPID:** Thomson, M., et al. (2016–2018). *Generic Event Delivery Using HTTP Push* (RFC 8030) & *VAPID* (RFC 8292). IETF. https://datatracker.ietf.org/doc/html/rfc8030
- **Service Workers:** W3C. `[year unverified]`. *Service Workers*. https://www.w3.org/TR/service-workers/

## Datasets & Media Provenance
- **WCS Camera Traps (via LILA BC):** Wildlife Conservation Society. `[year unverified]`. *WCS Camera Traps Dataset* (CDLA-Permissive-1.0). LILA BC. https://lila.science/datasets/wcscameratraps
- **Roboflow Datasets (CC BY 4.0):** `achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn`, `achyuts-workspace-83r3p/elephants-0e4tp-vdnfo`, `achyuts-workspace-83r3p/elephant-in-night-uebd3` (see `ml/DATA_PLAN.md` for exact URLs).
- **Pexels Videos (Pexels License, no standalone redistribution):** 7 eligible clips (`11760786`, `37219183`, `29636579`, `26172824`, `28159631`, `5482963`, `39158845`) in `ml/data/video/manifests/video_manifest_frozen.csv`.

---

# 17 — Final Results Summary

| Evaluation | Dataset / Scope | Selected `elephant_v2` (`0.35`) | COCO Baseline (`0.35`) | Key Takeaway |
|---|---|---|---|---|
| **Fresh Still-Image Holdout** | `elephant_v2_r1` test (`n=390`, `141` boxes) | `P=0.7143`, `R=0.6028`, `F1=0.6538`, `mAP50=0.6693`, `Neg FPR=0.0671` | `P=0.6241`, `R=0.5887`, `F1=0.6058`, `mAP50=0.5624`, `Neg FPR=0.1201` | `v2` outperformed COCO & `v1` |
| **Historical Still-Image** | `elephant_v1` test (`n=611`, `368` boxes) | `P=0.7759`, `R=0.4891`, `F1=0.6000`, `mAP50=0.6033`, `Neg FPR=0.0472` | `P=0.7643`, `R=0.3261`, `F1=0.4571`, `mAP50=0.4258`, `Neg FPR=0.0692` | `v2` outperformed COCO & `v1` |
| **Exploratory Continuous Video** | `7` Pexels clips (`138.743s`, `3` GT, `101.142s` neg) | `Recall=1.0` (`[0.2924, 1.0]` CP), `Prec=0.5000`, `F1=0.6667`, `FA=3` (`106.78/hr`) | `Recall=1.0`, `Prec=0.7500`, `F1=0.8571`, `FA=1` (`35.59/hr`) | COCO had fewer FAs on this small set |
| **Real-Time Playback** | `macOS arm64` `mps`, `imgsz=640`, `3,873` frames | `27.86 FPS`, median inference `22.224 ms`, median E2E `69.071 ms` | — | Real-time cadence feasible on Mac |
| **Controlled E2E System** | `asian_day_002.mp4` -> `Outbox` -> `mongod` -> mocked Push | `1` accepted -> `1` detection -> `1` alert -> `1` job -> `1` Push (`8.0 ms`) | — | Zero lost or duplicate records |
| **Software Test Suite** | Full `pytest` + `ruff` + JS + preservation | `211 passed`, `0 failed`, `4,058` labels & `4,058` images verified | — | Prototype software verified |
