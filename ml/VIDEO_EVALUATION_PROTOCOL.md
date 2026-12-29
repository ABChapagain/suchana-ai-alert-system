# Suchana Continuous-Video System Evaluation Protocol

## 1. Evaluation Objectives
This protocol defines how to evaluate Suchana's **end-to-end deployed prototype** (`elephant_v2` + `3-of-5` multi-frame confirmation + `30s` cooldown) on continuous video footage, independently of the still-image holdout benchmarks (`elephant_v1`, `elephant_v2_r1`) used for model selection.

## 2. Video Selection Criteria & Provenance
- **Do not use still-image holdout frames** as continuous video.
- **Provenance & Licensing:** Record `source_url`, `creator`, `licence`, `redistribution_permission`, and `sha256` in `ml/data/video/manifests/video_manifest.csv` before evaluation. Never fabricate missing metadata; mark unknown fields `unknown`.
- **Coverage Targets:**
  - **Positives:** Both Asian (`elephas maximus`) and African (`loxodonta africana`) elephants, across daylight and low-light/night/IR conditions where available.
  - **Hard Negatives:** Continuous footage of cattle, buffalo, other wildlife, vehicles, or moving foliage without elephants.
  - **Empty Scenes:** Static/ambient camera-trap or CCTV backgrounds to measure false alarms per monitoring hour.
- **Continuity:** Prefer unedited continuous clips (>=30s). If a video contains editorial cuts/discontinuities, split or mark `ignored` intervals around cuts so confirmation windows do not span unrelated scenes.

## 3. Ground-Truth Event Annotation Rules
- Annotate continuous elephant appearance intervals `(start_s, end_s)` in `event_annotations.csv`.
- **Separate events:** Two appearances in the same video are separate ground-truth events if the elephant(s) completely exit the frame (or are occluded) for **>= 10 seconds**, or across an explicit scene cut. Brief occlusions (<10s) within a continuous visit remain one event.
- **Multiple elephants:** One group visit is one ground-truth event (`elephant_count` recorded as peak simultaneous count).
- **Brief / partial / ambiguous:** Very brief (<1s) or heavily occluded (<25% body) appearances where species/presence is uncertain must be marked `is_ignored=true` (with notes) rather than guessed; ambiguous non-elephant animals are also marked `is_ignored=true` during evaluation matching.
- **Independence:** Never auto-accept model predictions as ground truth.

## 4. Detection Confirmation & Cooldown Semantics
- **Deployed defaults (`elephant_v2`):** `conf=0.35`, `imgsz=640`, `observation_interval=0.5s`, `confirmation=3/5`, `confirmation_max_age=5.0s`, `cooldown=30s`.
- **Modes:**
  - **Mode A (Offline media-time):** Uses `CAP_PROP_POS_MSEC` source timestamps for observation cadence, confirmation expiry, and cooldown so accelerated processing never alters temporal semantics.
  - **Mode B (Real-time paced):** Paces playback to wall-clock FPS to measure real processing FPS, inference latency, and backend acceptance latency.
- **Timestamps:** Source-media timestamps (`media_s`) are used for event matching; monotonic wall-clock durations (`ms`) are reported separately for processing/delivery latency.

## 5. One-to-One Event Matching Rules
- A predicted confirmed event at `pred_time_s` **matches** a ground-truth event `[start_s, end_s]` if `start_s <= pred_time_s <= end_s + 5.0` and the ground-truth event is not `is_ignored`.
  - **Justification of 5.0s post-event tolerance:** Because `confirmation_max_age_seconds = 5.0`, a valid 3-of-5 confirmation whose initial positive observations occurred before `end_seconds` can finish confirming shortly after the elephant exits the frame.
  - **Adjacent events:** Active GT events are sorted by `(start_seconds, end_seconds)` and matched to the earliest eligible event; predictions after a second event has already started match the active event rather than retroactively extending the prior event.
  - **Predefined sensitivity analysis:** `evaluate_video.py` also records `strict_within_event` metrics (`tail_tolerance_seconds = 0.0`) alongside the primary `5.0s` tolerance so sensitivity to post-exit confirmations is transparent without post-hoc rule changes.
- **One-to-one rule:** At most **one** predicted event matches each ground-truth event (the earliest matching prediction).
- **Repeated alerts:** Subsequent confirmed predictions inside the same ground-truth event are counted separately as `duplicate_alerts` and excluded from `matched_events` (so repeated alerts never inflate recall). In primary event precision, `duplicate_alerts` are reported separately rather than counted as false alarms; `precision_counting_duplicates_as_fp` is also derivable from `matched_events / (matched_events + false_alarm_events + duplicate_alerts)`.
- Predictions falling inside `is_ignored` intervals are excluded from TP/FP counts and logged separately.

## 6. Metric Definitions (Always Report Denominators)
- **Event Recall:** `matched_gt_events / total_non_ignored_gt_events`
- **Event Precision:** `matched_gt_events / (matched_gt_events + unmatched_false_alarm_events)`
- **Event F1:** `2 * Precision * Recall / (Precision + Recall)`
- **False Alarms per Hour (FA/hr):** `unmatched_false_alarm_events / (eligible_negative_seconds / 3600)`, where `eligible_negative_seconds` is total evaluated video duration minus positive GT and ignored interval durations.
- **Confirmation Latency:** `pred_time_s - gt_start_s` for matched events (median, mean, p90, `n`).
- **Processing Latency & FPS:** Wall-clock inference time (`ms`), end-to-end frame time (`ms`), and effective processing FPS (`frames / wall_seconds`). Never report Push provider acceptance as human notification-display latency.
- **Subgroups:** Report separately for `asian_elephant`, `african_elephant`, `daylight`, `low_light`, `cattle`, `buffalo`, `other_wildlife`, and `empty` when present in the manifest.
