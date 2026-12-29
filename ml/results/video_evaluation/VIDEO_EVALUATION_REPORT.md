# Suchana Exploratory Continuous-Video Evaluation Report (Phase 6C)

> [!WARNING]
> **Limited Exploratory Evaluation:** This evaluation uses 7 eligible Pexels clips (`138.743s` total, `101.142s` eligible negative exposure, `3` positive events, `ai_assisted_unverified` annotations, no low-light/IR footage, and no Nepal field footage). Results must **not** be interpreted as statistically robust field-safety performance.

## 1. Overall Experiment Comparison (`E1`–`E5`)

| Exp | Model & Settings | GT | Confirmed | Matched | Missed | FA | Dups | Recall | Wilson 95% CI | Clopper-Pearson 95% CI | Precision | F1 | FA/hr (Exact Poisson 95% CI) | Mean Latency (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---:|
| **E1** | COCO YOLO11n (`0.35`, `3/5`) | 3 | 4 | 3 | 0 | 1 | 0 | 1.0000 | `[0.4385, 1.0000]` | `[0.2924, 1.0000]` | 0.7500 | 0.8571 | 35.59 `[0.9012, 198.3144]` | 1.014 |
| **E2** | Elephant v1 (`0.50`, `3/5`) | 3 | 6 | 3 | 0 | 3 | 0 | 1.0000 | `[0.4385, 1.0000]` | `[0.2924, 1.0000]` | 0.5000 | 0.6667 | 106.78 `[22.0209, 312.0497]` | 1.014 |
| **E3** | Elephant v1 (`0.35`, `3/5`) | 3 | 6 | 3 | 0 | 3 | 0 | 1.0000 | `[0.4385, 1.0000]` | `[0.2924, 1.0000]` | 0.5000 | 0.6667 | 106.78 `[22.0209, 312.0497]` | 1.014 |
| **E4** | Elephant v2 (`0.35`, `3/5`) | 3 | 6 | 3 | 0 | 3 | 0 | 1.0000 | `[0.4385, 1.0000]` | `[0.2924, 1.0000]` | 0.5000 | 0.6667 | 106.78 `[22.0209, 312.0497]` | 1.014 |
| **E5** | Elephant v2 (`0.35`, `1/1`) | 3 | 6 | 3 | 0 | 3 | 0 | 1.0000 | `[0.4385, 1.0000]` | `[0.2924, 1.0000]` | 0.5000 | 0.6667 | 106.78 `[22.0209, 312.0497]` | 0.000 |

> [!NOTE]
> **Statistical Reporting Correction (Phase 7):** Phase 6C initially fell back to Wilson (`[0.4385, 1.0000]`) and normal-approximation (`[0.00, 105.36]` / `[0.00, 227.61]`) intervals because `scipy` was not installed. Exact Clopper-Pearson (`[0.2924, 1.0000]`) and exact two-sided Poisson exposure-based intervals (`[0.9012, 198.3144]` and `[22.0209, 312.0497]`) are now computed directly without changing any observed counts or point estimates. Both intervals assume independent events/exposure and do not establish population-level field reliability from this small exploratory sample.

- **Strict within-event matching (`0.0s` tolerance):** Identical to `5.0s` tolerance across all five experiments because all 3 positive clips confirmed within `1.001s`–`1.040s` of clip start.

## 2. Per-Video & Failure Analysis (`E4` vs `E1`)
- **Positives (`african_day_001`, `asian_day_001`, `asian_day_002`):** Matched `3/3` in all experiments (`1.001s`–`1.040s` confirmation latency under `3/5`).
- **Hard Negatives & Empty Scene:**
  - `cattle_001`: `0` false alarms for **E1**, **E4**, **E5** (improved over **E2/E3** which had `1` false alarm).
  - `buffalo_001`: `0` false alarms for **E1**; `1` false alarm (`conf=0.8327`) for **E2–E5**.
  - `wildlife_001` (rhinoceroses): `1` false alarm across **E1–E5** (`conf=0.6071` in **E4**).
  - `empty_001` (forest path): `0` false alarms for **E1–E3**; `1` false alarm (`conf=0.5330` at `t=9.009s`) for **E4/E5**.

## 3. Multi-Frame Confirmation Ablation (`E4` vs `E5`)
- On this short exploratory set, `3-of-5` (`E4`) and `1-of-1` (`E5`) produced **identical** recall (`1.0`), precision (`0.50`), and false alarms (`3`), because the false-positive scenes (`buffalo_001`, `empty_001` at `9.009s`, `wildlife_001`) triggered persistent multi-frame false positives rather than single-frame flicker. `3-of-5` added `1.014s` mean confirmation delay (`min=1.001s`, `max=1.040s`).

## 4. Real-Time Performance & Controlled End-to-End System Experiment
- **Real-time paced playback (`realtime_elephant_v2_035` on macOS arm64 MPS, `imgsz=640`):** `3,873` frames across `138.743s` source video in `139.019s` wall time (`27.86` processing FPS, `267` inference observations at `0.5s` cadence); median inference `22.224 ms` (mean `26.628 ms`, max `674.462 ms` warm-up), median end-to-end frame processing `69.071 ms`.
- **Controlled E2E (`asian_day_002.mp4` -> SQLite `Outbox` -> FastAPI -> MongoDB -> mocked `webpush`):** Accepted `1` event (`bd51db95-d863-41bd-96c6-0eceb77d44f8`), persisted `1` detection + `1` alert + `1` notification job, and completed `1` mocked Push call (`alert_to_job_ms = 0.0 ms`, `job_to_mocked_push_ms = 8.0 ms`, `0` pending/rejected).

## 5. Overall Model Assessment
- **Still-image fresh holdout (`n=390`):** Elephant v2 (`0.35`) achieved higher F1 (`0.6538` vs COCO `0.6058`) and lower negative FPR (`6.71%` vs COCO `12.01%`).
- **Continuous-video exploratory set (`n=7` clips, `101.142s` neg):** COCO (`E1`) had fewer false alarms (`1` vs `3` for `E4`), showing that Elephant v2 still exhibits false positives on close-up water buffalo, rhinoceroses, and one empty-forest-path frame sequence.
- **Decision:** Preserve `elephant_v2` (`conf=0.35`, `3-of-5`) as the controlled prototype configuration (do not tune on this tiny exploratory set), and report both still-image and exploratory video findings transparently.

## 6. Charts
- `ml/results/video_evaluation/charts/01_precision_recall_f1.png`
- `ml/results/video_evaluation/charts/02_matched_missed_events.png`
- `ml/results/video_evaluation/charts/03_false_alarms.png`
- `ml/results/video_evaluation/charts/04_confirmation_ablation.png`
- `ml/results/video_evaluation/charts/05_confirmation_latency.png`
- `ml/results/video_evaluation/charts/06_system_latency.png`
