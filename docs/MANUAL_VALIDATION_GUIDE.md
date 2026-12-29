# Manual Hardware & Browser Validation Guide

Use a **disposable test database** with no real subscriber Push endpoints during manual experiments.

## 1. Backend Startup (Single Worker)
```sh
(cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1)
```

## 2. Physical Mac Webcam & Live Preview
```sh
SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector
```
- **Expected:** OpenCV preview window opens, dashboard shows `Detector active · Monitoring active`, and `Watch live` streams frames. Press `Q` to exit.

## 3. Headless Webcam Operation
```sh
SHOW_PREVIEW=false SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector
```
- **Expected:** No OpenCV GUI window opens; `Ctrl+C` exits cleanly.

## 4. Timed Camera Pause / Resume
1. In the dashboard Camera Monitor, enter a pause reason (e.g. `Manual lens check`) and duration `15`, then click **Pause camera**.
2. **Expected:** Red pause banner appears with reason/expiry; detector logs `camera_released`, skips inference, and reports `Detector paused`; pending queued events continue delivering.
3. Click **Resume camera** (or wait for expiry) and verify capture resumes automatically.

## 5. Detector Heartbeat & Offline Status
1. Stop the detector (`Ctrl+C`).
2. **Expected:** Graceful shutdown heartbeat marks dashboard `Detector offline` immediately; if killed with `kill -9`, backend marks it `offline` after `HEARTBEAT_TIMEOUT_SECONDS=15`.

## 6. Backend Outage & Recovery
1. Stop backend (`Ctrl+C`) while detector runs.
2. **Expected:** Detector continues using cached settings for up to `SETTINGS_MAX_AGE_SECONDS=1800` (30 min), showing `degraded` / `cached`, and enqueues any events into `detector/runtime/events.sqlite3`.
3. Restart backend and verify queued events drain automatically.

## 7. Recorded Video Playback
```sh
SHOW_PREVIEW=false SOURCE_TYPE=video VIDEO_PATH=/path/to/clip.mp4 VIDEO_REALTIME=false ALLOW_VIDEO_ALERTS=false detector/.venv/bin/python -m detector.detector
```
- **Expected:** Processes frames using source timestamps and exits cleanly at EOF without sending external alerts.

## 8. Microsoft Edge Web Push & Authorized Isolated Notification Test
1. Open `http://127.0.0.1:8000` in **Microsoft Edge** on Windows/macOS.
2. Sign in as admin, click **Enable notifications**, and grant browser permission.
3. **Expected:** Subscription saves via `PUT /api/v1/push/subscription` (`*.notify.windows.com` accepted).
4. Trigger a single authorized test detection in an isolated test DB and confirm the Edge system notification appears with tag deduplication.

## 9. RTSP Camera (If Hardware Available)
```sh
SHOW_PREVIEW=false SOURCE_TYPE=rtsp RTSP_URL='rtsp://user:pass@camera-ip:554/stream' detector/.venv/bin/python -m detector.detector
```
- **Expected:** Logs and dashboard `camera_source` show `rtsp://camera-ip:554/stream` with credentials redacted.
