# Suchana

**AI-Based Elephant Detection and Real-Time Alert System Using Computer Vision**

MCA academic prototype for early-warning elephant detection. OpenCV (`webcam`, `video`, or `rtsp`) + checksum-verified YOLO11n (`elephant_v2`, class `0: elephant`) → `3-of-5` timed confirmation → SQLite durable outbox → FastAPI → MongoDB (`detections`, `alerts`, `notification_jobs`, `camera_audit`) → WebSocket + bounded concurrent Web Push → browser dashboard (`web/`).

An administrator can sign in, monitor detector readiness (`active`, `paused`, `degraded`, `error`, `starting`, `offline`), watch live preview frames, issue timed camera pauses with required reasons and audit history, browse captured images and event history, acknowledge alerts, and adjust confidence/cooldown settings. **This is a controlled academic prototype, not a certified standalone wildlife life-safety system.**

## Architecture

```mermaid
flowchart LR
  A["OpenCVSource (Webcam / Video / RTSP)"] --> B["YOLO11n (elephant_v2, conf 0.35)"]
  B --> C["3-of-5 Confirmation + 30s Cooldown"]
  C --> D[("SQLite Outbox (events.sqlite3)")]
  D --> E["FastAPI (--workers 1)"]
  E --> F[("MongoDB")]
  E --> G["WebSocket /ws/alerts"]
  E --> H["NotificationWorker (Web Push)"]
  G --> I["Admin Dashboard (web/)"]
  H --> I
```

Python 3.12, Ultralytics YOLO11n, OpenCV, FastAPI/Pydantic, official PyMongo `AsyncMongoClient`, Argon2, HS256 JWT (`60m` default); HTML, CSS, and native ES-module JavaScript.

```text
backend/             FastAPI, auth, rate limiting, ASGI upload guard, MongoDB, Push outbox, tests
detector/            Capture sources, model verification, 3-of-5 gate, SQLite outbox, worker, tests
web/                 Browser dashboard, live preview, timed pause UI, service worker
ml/                  Data plans, manifests, curation, training, still-image & video evaluation
docs/                Architecture, API, traceability, manual validation guide, final report evidence
scripts/             Local-secret setup and Playwright browser workflow check
REVISION_PROGRESS.md Detailed phase-by-phase engineering & verification log
```

## Requirements and environment

Use Python 3.12, MongoDB 7+, a modern browser (Chrome/Firefox/Safari/Edge), and an optional webcam or video file.

## Backend and detector setup

From the repository root on a fresh checkout:

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
python3.12 -m venv detector/.venv
detector/.venv/bin/python -m pip install -r detector/requirements.txt
backend/.venv/bin/python scripts/setup_local.py
```

`scripts/setup_local.py` generates ignored `backend/.env` and `detector/.env` with matching random `DETECTOR_API_KEY` and `JWT_SECRET` values (never commit real `.env` files).

## Model artifact restoration

Trained `.pt` weights are excluded from Git. Download `suchana_elephant_v2_release.zip` from the [v1.0.0-prototype GitHub Release](https://github.com/ABChapagain/suchana-ai-alert-system/releases/tag/v1.0.0-prototype) and restore the verified `elephant_v2` weights (`ml/models/elephant_v2/weights/best.pt`, SHA256 `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`, `5,454,874` bytes):

```sh
detector/.venv/bin/python -m detector.restore_model path/to/suchana_elephant_v2_release.zip
shasum -a 256 ml/models/elephant_v2/weights/best.pt
```

The detector fails closed on missing or mismatched weights and never silently falls back to COCO. Explicit COCO baseline mode (`MODEL_PROFILE=coco`, class `20: elephant`) is also supported when `detector/model/yolo11n.pt` (`0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`) is present.

## MongoDB, admin creation, and backend startup

```sh
brew services start mongodb-community@7.0
mongosh --quiet --eval 'db.runCommand({ping:1})'
cd backend
.venv/bin/python -m scripts.create_admin
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Use **one FastAPI worker** (`--workers 1`); rate limiting, WebSocket fan-out, and event/subscription locks are in-process.

## Running the detector

- **Webcam (with preview):** `SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector`
- **Headless mode (no GUI):** `SHOW_PREVIEW=false SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector`
- **Recorded video (alerts suppressed by default):** `SHOW_PREVIEW=false SOURCE_TYPE=video VIDEO_PATH=/path/to/clip.mp4 VIDEO_REALTIME=false ALLOW_VIDEO_ALERTS=false detector/.venv/bin/python -m detector.detector`
- **RTSP stream (credentials redacted in logs/status):** `SHOW_PREVIEW=false SOURCE_TYPE=rtsp RTSP_URL='rtsp://user:pass@host:554/stream' detector/.venv/bin/python -m detector.detector`

See [detector/README.md](detector/README.md) and [docs/MANUAL_VALIDATION_GUIDE.md](docs/MANUAL_VALIDATION_GUIDE.md) for camera lifecycle, `5s`/`15s` heartbeat states, `30m` offline settings freshness, and timed pause controls.

## Machine learning & evaluation summary

- **Still-image fresh holdout (`n=390`, `107` pos / `283` neg, `conf=0.35`, `imgsz=640`):** `elephant_v2` achieved Precision `0.7143`, Recall `0.6028`, F1 `0.6538`, mAP@0.5 `0.6693`, and Negative FPR `0.0671` (`19/283`), outperforming COCO YOLO11n (`F1=0.6058`, `Neg FPR=0.1201`) and `elephant_v1` (`F1=0.4083` at `0.50`). See [ml/results/comparison_v2/COMPARISON.md](ml/results/comparison_v2/COMPARISON.md).
- **Exploratory continuous-video evaluation (`7` Pexels clips, `138.743s` total, `3` GT events, `101.142s` negative exposure, `ai_assisted_unverified` annotations):** All configurations matched `3/3` GT events (Recall `1.0000`, Exact Clopper-Pearson 95% CI `[0.2924, 1.0000]`). However, COCO (`E1`) had `1` false alarm (`FA/hr=35.59`, `F1=0.8571`), whereas `elephant_v2` (`E4` `3/5` and `E5` `1/1`) had `3` false alarms (`buffalo_001`, `wildlife_001`, `empty_001`; `FA/hr=106.78`, `F1=0.6667`). See [ml/results/video_evaluation/VIDEO_EVALUATION_REPORT.md](ml/results/video_evaluation/VIDEO_EVALUATION_REPORT.md).

## Testing and verification

```sh
backend/.venv/bin/python -m pytest -q
backend/.venv/bin/ruff check .
node --check web/app.js web/monitor.js web/api.js web/push.js web/sw.js
backend/.venv/bin/python ml/scripts/verify_preservation.py --json
```

## Known limitations and attribution

- **Limitations:** No Nepal-local camera-trap/CCTV field footage; no eligible low-light/IR continuous video; small exploratory video sample (`138.743s`); physical webcam, live RTSP, real Microsoft Edge Push, and GitHub-hosted CI execution require local/hosted verification; single-worker backend deployment.
- **Attribution:** Ultralytics YOLO11 (`AGPL-3.0`), Roboflow datasets (`CC BY 4.0`), WCS Camera Traps via LILA BC (`CDLA-Permissive-1.0`), Pexels video clips (`Pexels License`, no standalone redistribution; raw clips excluded from Git). See [docs/final_report_evidence/16_REFERENCES_AND_DATA_PROVENANCE.md](docs/final_report_evidence/16_REFERENCES_AND_DATA_PROVENANCE.md).
