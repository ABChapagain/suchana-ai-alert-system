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
