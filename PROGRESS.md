# Suchana progress

## Phase 1 — initialization
- Inspected empty workspace (existing `.dist` preserved); initialized Git.
- macOS 26.4.1 / Apple Silicon; default Python 3.9.6.
- Flutter 3.41.2 / Dart 3.11.0 installed; Android SDK 36.1, Java 21 and licenses ready.
- MongoDB installed. Project-local Python 3.12 setup in progress.
- No user credentials or secrets supplied; setup will generate local secrets and prompt for admin credentials.

## Phase status
1. Initialization: complete; local Python 3.12.14 installed, Flutter scaffold generated
2–5. Backend, authentication, detections, alerts, WebSocket: complete; 13 real MongoDB integration tests passed; Ruff passed
6–10. Flutter application: implemented; analyzer/widget/build verification in progress
11. Detector: pending
12. Integration: pending; physical webcam/phone verification must be recorded honestly
13. Dataset/Colab support: pending
14. Final tests and documentation: pending

## Decisions
- Official PyMongo AsyncMongoClient; single FastAPI worker for in-process WebSocket fan-out and event serialization.
- MongoDB standalone supported. Compensating cleanup for failed detection/alert writes; no replica-set requirement for the prototype.
- Authenticated images; WebSocket authentication in first message so JWTs stay out of URLs/access logs.
- Initial model is official pretrained YOLO11n; custom best.pt remains future work.
- Generated local secrets with `backend/.venv/bin/python scripts/setup_local.py`; files excluded by Git, mode 0600.
- Run backend checks: `backend/.venv/bin/pytest backend/tests -q` and `backend/.venv/bin/ruff check backend scripts`.
- Flutter uses Riverpod 3.3.2, the resolved compatible version for installed Flutter 3.41.2; lockfile records exact dependencies.
- Backend phase checks: all 13 tests passed, including WebSocket delivery, against a temporary mongod process. Two upstream test-client deprecation warnings remain.
