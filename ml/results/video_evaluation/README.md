# Video Evaluation Output Directory

Populated by `ml/scripts/evaluate_video.py` during Phase 6B. Each run writes:
- `config.json` — Frozen model, confirmation, cooldown, manifest, and annotation parameters.
- `summary_metrics.json` — Overall and subgroup event metrics, denominators, and latency summaries.
- `video_results.csv` — Per-video durations, GT counts, matched/unmatched/duplicate counts, and FPS.
- `gt_event_results.csv` — Per-ground-truth-event match status and confirmation latency.
- `predicted_event_results.csv` — Per-confirmed-prediction match classification (`matched`, `duplicate`, `false_alarm`, `ignored`).
- `latency_measurements.csv` — Per-frame and per-event monotonic timing measurements.
- `false_alarm_examples/` and `failure_examples/` — Sampled FP/FN frame overlays.
- `comparison_table.csv` and `REPORT.md` — Comparative summary across `experiment_configs.json`.
