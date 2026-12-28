# Suchana

**AI-Based Elephant Detection and Real-Time Alert System Using Computer Vision**

MCA III Semester academic prototype for Nepal. Laptop OpenCV + pretrained YOLO11n → FastAPI → MongoDB → authenticated WebSocket → browser app.

An administrator can sign in, monitor detector status, receive in-app warnings, browse captured images and history, acknowledge alerts, and adjust confidence/cooldown settings. Inference runs on the laptop, never on the phone. No custom model has been trained and no accuracy is claimed.

## Architecture

```mermaid
flowchart TD
  A[Laptop webcam] --> B[OpenCV frame capture]
  B --> C[YOLO11n elephant detection]
  C --> D[Confidence threshold and cooldown]
  D --> E[Authenticated image upload]
  E --> F[FastAPI]
  F --> G[(MongoDB records)]
  F --> H[Local JPEG storage]
  F --> I[Authenticated WebSocket]
  I --> J[browser warning]
  J --> K[History, acknowledgement and settings]
  K --> F
```

Python 3.12, Ultralytics YOLO11n, OpenCV, FastAPI/Pydantic, official PyMongo async, Argon2, JWT; HTML, CSS and native JavaScript.

```text
backend/             FastAPI, authentication, MongoDB, tests, admin script
detector/            Webcam inference, event policy, network worker, tests
web/                  Browser dashboard and live alerts
ml/                  Dataset layout, validator, training script, Colab notebook
docs/                Architecture, API, database, testing and viva notes
scripts/             Local-secret setup and Chrome workflow test
PROGRESS.md          Actual verification results and outstanding work
```

## Requirements and environment

Use Python 3.12, MongoDB 7+ locally or Atlas, a modern browser and a webcam. On macOS install Python with `brew install python@3.12` if needed.

## Backend setup

From the repository root on a fresh checkout:

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
python3.12 -m venv detector/.venv
detector/.venv/bin/python -m pip install -r detector/requirements.txt
backend/.venv/bin/python scripts/setup_local.py
```

The setup script generates ignored `backend/.env` and `detector/.env`, random JWT/API secrets, and matching detector keys. It preserves existing files. The supplied `.env.example` placeholders are intentionally rejected as real secrets. For manually edited configuration, keep detector keys identical. `.env` paths resolve relative to each project, independently of your terminal directory. Exact tested Python packages are recorded in each `requirements-lock.txt`; use them for a reproducible installation on a compatible Python/OS, or use the bounded requirements and rerun checks after updates.

## MongoDB

This Mac already has MongoDB 7 installed and running. To install it on another Mac, follow the [official macOS guide](https://www.mongodb.com/docs/manual/tutorial/install-mongodb-on-os-x/). For the version installed here:

```sh
brew services start mongodb-community@7.0
mongosh --quiet --eval 'db.runCommand({ping:1})'
```

Set `MONGODB_URI=mongodb://127.0.0.1:27017` and `MONGODB_DATABASE=suchana` in `backend/.env`. For Atlas, replace the URI with your cluster connection string, configure an authorized database user and network access, and URL-encode special characters in credentials. Keep the URI private. Do not expose a local unauthenticated MongoDB service to the LAN. Tests start their own temporary MongoDB process and never read your real database URI.

## Create the administrator and run FastAPI

```sh
cd backend
.venv/bin/python -m scripts.create_admin
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

The script prompts for name, email and a password of 12–256 characters; password input is hidden. No public registration exists. A duplicate email is rejected without changing the account. Use **one worker**: WebSocket fan-out and create/delete serialization are in-process. Do not add `--workers 2` or run multiple backend instances without replacing those mechanisms.

Health: `http://127.0.0.1:8000/health`. Swagger: `http://127.0.0.1:8000/docs`. Configure `HOST`/`PORT` in examples for reference; the uvicorn command's flags control the listening address. FastAPI fails startup with a useful message when MongoDB is unavailable; later database failures return structured 503 responses.

## Run the laptop detector

In another terminal, from the repository root:

```sh
detector/.venv/bin/python -m detector.detector
```

Allow macOS camera access for the terminal/app running Python. Default camera index is 0. Press **Q** in the preview or **Ctrl+C** in the terminal to stop. The camera is released on exit. `SHOW_PREVIEW=false` supports running without a preview; Ctrl+C still stops it.

The default `model/best.pt` does not exist initially, so documented fallback loads official `yolo11n.pt`, downloading it from Ultralytics on first use. Only class names matching `elephant` are accepted. The detector polls backend settings every 15 seconds and sends heartbeats every 10 seconds; defaults are confidence 0.60 and cooldown 30 seconds. It keeps last-known settings during outages. Network calls run outside the capture loop. Pending uploads retry with the same event ID so a lost response does not create another alert. See [detector limitations](detector/README.md).

## Open Suchana

Visit [the dashboard](http://127.0.0.1:8000/) and sign in with your administrator credentials. FastAPI serves web/index.html, style.css and JavaScript modules directly. Edit and refresh without a build step. For another device on a trusted development network use the laptop LAN address on port 8000. Use HTTPS outside local testing.

The browser uses a tab session for the JWT. Sign out on shared devices. Keep the tab open for MP3 alerts or opt into Web Push below. Reconnecting refreshes records. The detector still runs separately on the camera laptop.

See [testing](docs/testing.md) and [progress](PROGRESS.md).

## Custom training

See [ML guide](ml/README.md) and [Colab notebook](ml/notebooks/train_elephant_yolo.ipynb). Collect licensed images, annotate `0 elephant`, split by source/capture session, validate labels, fine-tune YOLO11n, and retain actual precision, recall and mAP outputs. Place resulting `best.pt` in `detector/model/` and set `YOLO_MODEL_PATH=model/best.pt`. Use `ALLOW_PRETRAINED_FALLBACK=false` to require your configured weights. No dataset size, accuracy or field deployment is asserted.

## Troubleshooting

| Symptom | Check |
|---|---|
| Backend cannot start | MongoDB service/Atlas access, private URI, valid random secrets |
| Login fails | Create the admin first; correct email/password; no public registration |
| Detector receives 401 | Matching `DETECTOR_API_KEY` in both `.env` files |
| No camera frame | macOS Privacy & Security → Camera; close competing webcam apps; camera index |
| No elephant event | Elephant class, current threshold, cooldown, visible elephant, backend reachability |
| Upload rejected with 422/429 | Threshold, UTC timestamp/clock, or server cooldown; logs identify rejection |
| Phone cannot connect | Same Wi-Fi, correct LAN IP, host `0.0.0.0`, port/firewall, server address |
| Images unavailable | Refresh to retry, check login and backend upload directory permissions |
| Live alerts disconnected | Backend running, WS URL, token expiry; reconnect refreshes stored history |
| Colab out of GPU memory | Reduce batch/image size; document changed experiment settings |

## Academic scope and limitations

This is a single-laptop, single-detector prototype, not a proven wildlife safety system. Webcam range, darkness, motion blur, occlusion and domain shift affect detections. Cooldown limits repeated notifications; it does not track individual elephants. Threshold and confidence are not accuracy measurements. Today’s dashboard count uses a UTC day and is labeled accordingly; individual timestamps display in the phone’s local timezone.

Images are stored on the backend disk and served only to authenticated users. Back up MongoDB and the upload directory together. MongoDB standalone support uses compensating cleanup rather than a transaction: abrupt crashes between writes can leave an orphan record/image. WebSocket delivery is live, not durable; REST is the source of truth. There is no background FCM, offline durable detector queue, model training result, release signing, or field validation. See [architecture](docs/architecture.md), [API](docs/api.md), [database](docs/database.md), and [viva guide](docs/viva.md).

## Live camera and sound

Run the detector with `SHOW_PREVIEW=false detector/.venv/bin/python -m detector.detector` to use the dashboard without a separate OpenCV window. Choose **Watch live** on Dashboard. The detector shares annotated JPEGs on demand, up to about four displayed frames per second. **Stop preview** stops viewing while detection continues. Hiding the tab pauses preview requests. Preview frames stay in memory. Detection snapshots still follow normal storage rules.

Replace `web/alert.mp3` and hard-refresh the dashboard to change the alarm. Click **Enable sound** to hear a test chime. This browser remembers the choice until you mute alerts. If playback is blocked, click **Audio unavailable · Retry**. Each new elephant WebSocket alert plays that chime with a visual warning showing confidence and local detection date, time and timezone. **Mute alerts** silences the chime. Keep the tab connected and allow audio. Suspended tabs can miss live alerts.

**Disable camera** releases the detector webcam and pauses detection for all users. **Enable camera** resumes capture while the detector process is running. The choice persists in MongoDB. The detector checks permission through the preview endpoint even when nobody is watching. Startup requires backend contact and a six-second lapse in permission renewal pauses capture until connectivity returns. Stop preview only closes your own view.

## Install and enable background notifications

Use localhost for desktop development. Phones require a trusted HTTPS origin serving the application, API and WebSocket. Plain LAN HTTP cannot register Web Push. Set VAPID_SUBJECT in backend/.env to a real mailto contact before deployment. Keep JWT_SECRET stable because it also derives the push signing key. After rotating it, disable and re-enable subscriptions.

Sign in, expand Background notifications under Camera monitor and enable notifications. Allow the browser prompt. Use the browser install menu if available. On iOS/iPadOS 16.4+ first use Safari Share → Add to Home Screen, then launch that icon and enable notifications. Close the dashboard and trigger a controlled detection to verify delivery. Notifications show time, count if known and confidence on the lock screen. Tapping opens Alerts and may require login. Explicit sign-out removes the device subscription. Closing the tab preserves it.

The detector and backend must stay running with internet access. Web Push uses browser providers and a two-minute expiry. Delivery depends on browser and OS policies. Device settings control notification sound. The custom MP3 plays only in an open dashboard. The worker caches no camera frames or authenticated responses.

### Controlled elephant_v2 prototype

The detector now defaults to checksum-verified elephant_v2 (class0, confidence0.35, imgsz640) with provisional3-of-5 timed observation confirmation. Existing backend saved thresholds remain authoritative; select0.35 in dashboard Settings for the recommended experiment. Explicit COCO baseline mode remains available. See [detector configuration, artifact restoration and commands](detector/README.md). This remains an academic prototype, not a validated standalone safety system.

Phase3 adds a SQLite detector outbox and persisted authorized settings. Offline detection continues only with a valid enabled cache; unknown authorization stays paused. See [durable delivery and recovery](detector/README.md#phase-3-durable-acceptance-and-offline-operation). Locally queued events are not confirmed remote notifications.
