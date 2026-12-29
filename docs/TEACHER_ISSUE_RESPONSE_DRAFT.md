# Draft Teacher-Feedback Response (GitHub Issue #1)

All 26 review items have been addressed across Phases 1–8B (`23` Verified, `3` Implemented but Partially Verified pending physical hardware/field footage).

- **Repository:** https://github.com/ABChapagain/suchana-ai-alert-system
- **Release (`v1.0.0-prototype`):** https://github.com/ABChapagain/suchana-ai-alert-system/releases/tag/v1.0.0-prototype
- **Verified CI Run:** https://github.com/ABChapagain/suchana-ai-alert-system/actions/runs/52480980677 (`lint-and-test`: `success`)

### Key Improvements Implemented
- **ML & Data:** Grouped splits with documented leakage checks (`ml/scripts/validate_dataset.py`), WCS wildlife hard negatives, and `elephant_v2` (`conf=0.35`, `imgsz=640`, SHA256 `f9552c11...`) replacing the COCO fallback.
- **Detector Reliability & Lifecycle:** `3-of-5` confirmation (`0.5s` cadence, `5s` expiry), atomic cooldown, SQLite durable `Outbox` (`detector/storage.py`), headless GUI isolation (`SHOW_PREVIEW=false`), `webcam`/`video`/`rtsp` sources (with RTSP credential redaction), `5s`/`15s` heartbeat states, and `30m` offline settings freshness.
- **Backend, Push & Security:** Timed administrative pause (`15m`/`60m`, required reason, `camera_audit`), durable MongoDB `notification_jobs` outbox with bounded concurrent Web Push (`max_concurrency=5`, SSRF endpoint validation, `max_redirects=0`, Edge WNS `*.notify.windows.com`, per-user cap `5`), sliding-window rate limiting (`5/60s` login), ASGI early upload guard (`401`/`413`), and `60m` JWT default.

### Evaluation & Testing Summary
- **Fresh Still-Image Holdout (`n=390`):** `elephant_v2` (`0.35`) achieved `P=0.7143`, `R=0.6028`, `F1=0.6538`, `mAP50=0.6693`, `Neg FPR=6.71%` (`19/283`), outperforming COCO (`F1=0.6058`, `Neg FPR=12.01%`) and `elephant_v1` (`F1=0.4083` at `0.50`).
- **Exploratory Continuous Video (`7` Pexels clips, `138.743s`, `3` AI-assisted GT events, `101.142s` negative exposure):** All models matched `3/3` events (Recall `1.0`, Exact Clopper-Pearson 95% CI `0.2924–1.0000`), with `3` false alarms for `elephant_v2` (`F1=0.6667`, `106.78 FA/hr`) vs `1` for COCO (`F1=0.8571`, `35.59 FA/hr`). Multi-frame confirmation (`3/5`) did not reduce persistent false positives on these short clips and added `1.014s` mean delay.
- **Automated Tests:** `212` local Python tests passing; Ruff, JS syntax checks, and GitHub-hosted CI (`lint-and-test`) passing.

### Remaining Limitations
- No Nepal-local field footage or eligible low-light/IR continuous video; physical Mac webcam, live RTSP stream, and real Microsoft Edge Web Push subscription remain instruction-documented (`docs/MANUAL_VALIDATION_GUIDE.md`) rather than hardware-tested in this environment.
