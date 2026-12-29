# Suchana controlled academic prototype detector

The selected default is custom **elephant_v2 / YOLO11n**, class **0 elephant**, frame confidence **0.35**, image size **640**. Fresh holdout P/R/F1 .7143/.6028/.6538 and negative-image FPR .0671 motivated selection. These are still-image research results, not safety certification or accuracy guarantees. See `ml/results/comparison_v2/COMPARISON.md`.

## Run locally

From Terminal on this Mac:

```sh
cd /Users/abchapagain/Documents/PROJECTS/suchana-ai-alert-system
detector/.venv/bin/python -m detector.detector
```

Use the existing detector `.env` and backend setup from the root README; do not replace existing credentials. New installations can copy `detector/.env.example` to `detector/.env` and set DETECTOR_API_KEY to the backend's configured detector key. The backend must be running. Enable the camera through existing dashboard controls. Q exits the local preview; Control+C exits headless mode. SHOW_PREVIEW=false avoids GUI calls.

Explicit baseline mode:

```sh
MODEL_PROFILE=coco YOLO_MODEL_PATH= detector/.venv/bin/python -m detector.detector
```

COCO uses verified `detector/model/yolo11n.pt` and class20. V2 uses `ml/models/elephant_v2/weights/best.pt` and exactly class0. Optional YOLO_MODEL_PATH overrides must match the selected profile's checksum; relative paths resolve from detector/, independently of working directory. Unknown profiles, wrong hashes, wrong classes and missing weights fail closed. ALLOW_PRETRAINED_FALLBACK is obsolete and ignored: no automatic download or fallback.

On load failure the process logs recovery guidance, attempts an inactive heartbeat and exits. If backend is unreachable, its existing heartbeat expiry governs stale status. No ready heartbeat is sent before successful model loading. Logs show profile, full SHA256, class IDs and image size. Existing heartbeat/event model_name includes profile and confirmation count/age. Model settings require process restart.

## Artifact restoration (local, no publication)

Version: elephant_v2, frozen training revision elephant_v2_r1. Architecture YOLO11n. Artifact SHA256:

`f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`

Keep weights outside Git (`*.pt` ignored). Copy the verified best.pt from a trusted local handoff into `ml/models/elephant_v2/weights/best.pt`, or restore only that member from the existing returned archive:

```sh
detector/.venv/bin/python -m detector.restore_model ml/models/elephant_v2/suchana_elephant_v2_training_results.zip
shasum -a 256 ml/models/elephant_v2/weights/best.pt
```

Restoration verifies the pinned checksum and refuses to overwrite a different artifact. No datasets or archives need be committed. A recipient needs a separately supplied verified weight file or archive; cloning Git alone is insufficient. Training: original COCO initialization,88 epochs,best68,Tesla T4. Full provenance in model card and archive_verification.json. Ultralytics models/code use AGPL-3.0 or applicable enterprise terms; dataset licences remain separate. No unrestricted redistribution claim or external publishing is made here.

## Confirmation and timing

Provisional defaults (not validated on video):

- CONFIRMATION_HITS=3 and CONFIRMATION_WINDOW=5.
- OBSERVATION_INTERVAL_SECONDS=0.5: at most2 inference observations/second.
- CONFIRMATION_MAX_AGE_SECONDS=5: observations age out at5 seconds.
- CONFIDENCE_THRESHOLD=0.35; ALERT_COOLDOWN_SECONDS=30.

Each successful fresh capture selected for inference supplies one boolean after class/confidence filtering. Multiple elephants are one positive observation. Negative frames occupy the window. Events require a positive current observation and at least3 positives among the latest5 valid, unexpired observations, followed by the existing cooldown gate. Observation history has bounded length and is not an indefinite counter.

Capture continues between inference observations to drain webcam frames. Byte-identical captures do not count again while in the window; consecutive identical captures remain suppressed. This is conservative: a perfectly static/frozen stream can delay confirmation. Driver timestamps are not available here; hashes cannot prove sensor acquisition independence for changing buffers. Camera failure or pause clears state; settings changes clear incompatible evidence. Cooldown remains independent and is not reset by pause. A result that aged beyond5 seconds during inference cannot emit an event.

Three consecutive positives can confirm roughly1 second after the first accepted positive if capture/inference keep up; sparse positives can span more of the5-second window. Inference and network time add delay. This is a cadence calculation, not measured alert latency or an established accuracy improvement. Event submission starts cooldown when accepted by the existing worker queue; delivery semantics remain unchanged.

## Backend settings precedence

Backend settings remain authoritative when available. New databases seed confidence0.35; existing saved thresholds are **not migrated**. For the recommended experiment, open existing dashboard Settings and save confidence0.35. Otherwise its saved value (for example0.60) overrides the local default. Startup fallback uses local confidence until settings load. Active threshold is visible in the existing preview/settings interface. Restart to change confirmation/profile environment values.

Existing webcam capture, overlay boxes, preview transport, authentication, WebSockets, event history and Web Push paths are retained. Network queue remains bounded/in-memory with existing retry/drop behavior; it is not durable offline delivery. No application UI redesign, alert security changes or video/RTSP source support was added.

## Verify

```sh
backend/.venv/bin/python -m pytest detector/tests -q
backend/.venv/bin/python -m pytest ml/tests -q
backend/.venv/bin/python -m pytest -q
backend/.venv/bin/ruff check .
```

Actual model-load and three-image smoke evidence is saved in `ml/results/v2_integration_smoke.json`. This reuses existing images and is not an independent evaluation. Webcam operation and real video confirmation accuracy/latency still need a controlled manual run. Partial WCS annotation review, only8 fresh Asian images, missing Nepal data and unknown capture conditions remain limitations. Never use this academic prototype as a standalone wildlife safety system.

## Phase 3: durable acceptance and offline operation

This section supersedes the earlier in-memory queue and six-second permission-expiry descriptions.

Capture/confirmation remains separate from acceptance and delivery. The capture loop performs a short local SQLite transaction; network requests run only in background threads. Atomic acceptance uses a Python lock plus SQLite `BEGIN IMMEDIATE`: inspect UUID/capacity/camera cooldown, insert metadata and JPEG BLOB, update persisted cooldown, commit, then advance monotonic in-process cooldown. Failed storage does not consume cooldown; it logs `durable_enqueue_failed event_not_accepted`. Synchronous disk work can still delay capture during slow/full disk conditions.

Default database: `detector/runtime/events.sqlite3`; settings cache: `detector/runtime/settings.json`. Optional QUEUE_PATH and SETTINGS_CACHE_PATH resolve relative to detector/ unless absolute. Runtime data is Git-ignored. JPEG evidence is inside the transaction (no orphan snapshot-file window). Events retain UUID, original timestamp, confidence/model/camera/boxes, evidence hash, pending/delivered/rejected status, attempts, retry time and last error. Credentials are not queued. SQLite uses FULL synchronization. Never edit or delete the queue while the detector runs.

Limits:1000 pending+rejected events and256MiB logical queued data by default; configurable QUEUE_MAX_EVENTS/QUEUE_MAX_BYTES. SQLite database pages are also capped approximately to the byte limit plus256KiB, with minimum256KiB. Rollback journals can temporarily require additional disk space (budget roughly twice the database limit). Delivered JPEGs are cleared only after acknowledgement; the latest1000 delivered metadata rows remain. Disk exhaustion/saturation rejects new acceptance visibly, without discarding accepted events. Rejected events retain evidence and consume capacity until investigated. No automatic retention deletion of undelivered records.

In-process cooldown uses monotonic elapsed time; restart uses persisted wall-clock acceptance time (backward wall-clock jumps conservatively delay acceptance). Restart cannot guarantee elapsed real time under arbitrary clock changes. Multiple SQLite connections serialize acceptance; one POSIX file-lock owner performs network delivery per queue. Supported runtime platforms for this lock are macOS/Linux. Run one detector process per camera/settings cache.

At-least-once delivery attempts use bounded8s HTTP timeouts (3s connect), capped exponential backoff with75–100% jitter (maximum256s with current exponent cap). Timeouts/refusal,401/403,408/429 and5xx remain pending without an attempt-count drop limit. Authentication errors require operator correction. Other4xx become visible rejected records; malformed success acknowledgements retry. Shutdown stops new work, waits up to20s and retains all unacknowledged events. Status logs show connectivity, cache retrieval time, queue counts/oldest age and retry errors. A queued event is NOT an alert delivered to users.

Backend event UUID and alert detection-ID unique indexes already existed and are preserved; no destructive index migration is performed. New normalized payload/evidence fingerprints reject conflicting UUID reuse with409. Legacy records compare available semantic metadata (legacy evidence hash cannot be reconstructed exactly). Duplicate acceptance returns200 and does not reschedule notifications. If detection persistence succeeds but alert persistence fails, retry repairs the missing unique alert. Events older than one day are now accepted with original timestamps; future timestamp validation remains. `detected_at_original` preserves microsecond timestamp text alongside MongoDB's millisecond datetime.

Backend camera-disable/threshold checks remain authoritative for first ingestion. Delayed events rejected by changed policy remain quarantined locally; restoring connectivity does not override administrator decisions. Backend receipt-time cooldown can return429 during backlog recovery; these now retry rather than disappear. The application's in-process lock serializes distinct-event cooldown for its supported single backend worker; distributed multi-worker cooldown is NOT guaranteed by this phase. UUID uniqueness itself remains database-enforced.

There is still a crash window after MongoDB persistence and before WebSocket/BackgroundTasks push dispatch. Retry repairs storage, but does not replay these notifications. Notification delivery is best effort, not exactly once or durably guaranteed. Standalone MongoDB and image storage are not one atomic transaction; a crash can leave an unreferenced backend image. These are explicit remaining limitations.

### Settings authority

Validated backend settings are atomically written (fsync+replace) with schema1 and retrieval time. Cache includes confidence/cooldown and explicit camera_enabled. Invalid responses leave a valid cache intact. With a valid enabled cache, capture/inference/confirmation continue during outages and enqueue locally; a disabled cache stays disabled. First offline startup with no valid cache stays paused until authorized settings arrive. Local threshold defaults do NOT authorize unknown camera state. Settings have no automatic offline expiration in this phase: last authorization persists, including across restart; remote changes cannot be learned while disconnected. Timestamp/freshness is logged. Timed administrative pause is deferred to Phase4.

### Inspect and recover

From repository root:

```sh
sqlite3 detector/runtime/events.sqlite3 "SELECT status,count(*),min(accepted) FROM events GROUP BY status;"
sqlite3 detector/runtime/events.sqlite3 "SELECT id,status,attempts,retry_at,error FROM events WHERE status!='delivered';"
```

Stop detector before backups: copy the entire runtime directory to a safe location. Investigate rejected payload/policy first. After correcting the cause, requeue a specifically approved ID (retain its payload/UUID):

```sh
sqlite3 detector/runtime/events.sqlite3 "UPDATE events SET status='pending',retry_at=0 WHERE id='REPLACE_WITH_REVIEWED_UUID' AND status='rejected';"
```

Do not delete undelivered rows to free space. Back up, investigate and increase limits/disk capacity where appropriate. At-cap SQLite may require extra headroom to update delivery status; retain backup before changing limits. The cache contains no credentials but queue images may contain sensitive camera evidence; restrict access to the runtime directory.

### Controlled outage test, without external notifications

The automated experiment uses isolated temporary MongoDB, mocked notifications and HTTP failure injection:

```sh
backend/.venv/bin/python -m pytest backend/tests/test_delivery_reliability.py::test_local_outage_restart_and_lost_ack_experiment -q
backend/.venv/bin/python -m pytest detector/tests/test_reliability.py -q
```

For a manual camera experiment, use a disposable backend database with no Push subscriptions. Start backend with the root README command, start detector, enable camera and verify authorized settings were cached. Stop only that backend process with Control+C; leave detector running. Observe disconnected/cache/queue logs and use the SQLite count query above. Restart the same backend command; pending records should drain while original timestamps remain. Do not perform this experiment against real subscribers. Lack of elephant detections yields zero queue events; do not fabricate observations. These are local engineering tests, not field-reliability or latency measurements.

Exact local backend restart command (repository root, disposable test configuration and MongoDB already running):

```sh
(cd backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1)
```

In another terminal:

```sh
detector/.venv/bin/python -m detector.detector
```

Use Control+C in the backend terminal only to simulate outage, then repeat its command to recover. Do not enable real external notification subscriptions in this test environment.

## Phase 4: camera lifecycle, headless mode, heartbeat, freshness, and video/RTSP

### Detector states and heartbeat

- `HEARTBEAT_SECONDS=5` (provisional default) and backend `HEARTBEAT_TIMEOUT_SECONDS=15` (provisional default).
- Detector states reported in heartbeats and `/api/v1/system/status`:
  - `active`: detection authorized (`online`), camera healthy, inference ready, backend connected, queue healthy, no pending/rejected backlog.
  - `paused`: detection intentionally paused (timed pause, maintenance lock, or expired/missing offline authorization); capture released and inference skipped, while settings polling, heartbeats, and queued event delivery continue.
  - `degraded`: detection enabled, but camera reconnecting, backend disconnected, operating on `cached` offline settings, or queue has pending/rejected events.
  - `error`: model/inference not ready, queue storage failure, or fatal source error (e.g. missing/invalid video file).
  - `offline`: derived by backend when heartbeat is missing, older than `HEARTBEAT_TIMEOUT_SECONDS`, or `shutting_down=true`.

### Headless operation

- Set `SHOW_PREVIEW=false` to run without any `cv2.imshow`, `cv2.waitKey`, or `cv2.destroyAllWindows` GUI calls.
- Even if `SHOW_PREVIEW=true`, any GUI error (`cv2.error`, missing display) disables only the local OpenCV window without terminating capture, inference, or network delivery.

### Offline authorization freshness

- `SETTINGS_MAX_AGE_SECONDS=1800` (provisional 30 minutes).
- While backend is unreachable, an enabled cache authorizes detection only within `SETTINGS_MAX_AGE_SECONDS` (and without backward wall-clock jumps >60s).
- Once expired, detection enters `paused` (`settings_source=expired`) until backend settings are revalidated.
- Disabled or maintenance-locked caches remain disabled even after expiry. An offline timed pause auto-resumes only if the cache is still within `SETTINGS_MAX_AGE_SECONDS` and no maintenance lock applies.
- Tradeoff: 30 minutes balances short-outage continuity against respecting remote administrative pauses; it is a provisional prototype policy, not a validated field-safety policy.

### Camera sources (webcam, recorded video, RTSP)

- **Webcam (default):** `SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector`
- **Headless webcam:** `SHOW_PREVIEW=false SOURCE_TYPE=webcam CAMERA_INDEX=0 detector/.venv/bin/python -m detector.detector`
- **Recorded video (offline, no real alerts by default):** `SHOW_PREVIEW=false SOURCE_TYPE=video VIDEO_PATH=/path/to/clip.mp4 VIDEO_REALTIME=false ALLOW_VIDEO_ALERTS=false detector/.venv/bin/python -m detector.detector`
  - Uses source-media timestamps (`CAP_PROP_POS_MSEC`) for confirmation/cooldown in `VIDEO_REALTIME=false` mode, does not loop unless `VIDEO_LOOP=true`, and exits cleanly at EOF.
- **RTSP stream:** `SHOW_PREVIEW=false SOURCE_TYPE=rtsp RTSP_URL='rtsp://user:pass@host:554/stream' detector/.venv/bin/python -m detector.detector`
  - Embedded credentials are stripped from `camera_source`, logs, heartbeats, and frontend responses, and reconnects use bounded exponential backoff (`RECONNECT_BASE_SECONDS=1.0`, `RECONNECT_MAX_SECONDS=30.0`).
