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
