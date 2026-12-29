# 02 — Requirements and Scope

- **Functional Scope:**
  - Single-class elephant detection (`0: elephant`) with explicit `coco` baseline mode (`20: elephant`) and fail-closed SHA256 verification (`detector/models.py`).
  - Input sources: local webcam (`SOURCE_TYPE=webcam`), recorded video (`SOURCE_TYPE=video`), and RTSP stream (`SOURCE_TYPE=rtsp` with credential redaction) (`detector/source.py`, `detector/config.py`).
  - Admin web dashboard (`web/index.html`, `web/app.js`, `web/monitor.js`, `web/push.js`, `web/sw.js`) for live preview, timed pause/resume, detection history, alert acknowledgement, and Web Push subscription.
- **Non-Functional & Deployment Scope:**
  - Single FastAPI Uvicorn worker (`--workers 1`) with standalone MongoDB (`backend/README.md`).
  - Single POSIX-locked delivery worker per SQLite queue on macOS/Linux (`detector/worker.py`).
  - **Out of Scope / Explicit Non-Goals:** Multi-worker distributed rate limiting or distributed cooldown, MongoDB replica-set transactions, automated model retraining in CI, and life-safety certification.
