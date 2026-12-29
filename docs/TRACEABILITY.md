# Teacher Feedback Traceability & Final Engineering Audit (Phase 6A)

Status legend:
- **Verified**: Implemented and verified with deterministic tests/experiments in this environment.
- **Partially verified**: Implemented and tested with mocks/isolated fixtures, but real hardware/external service (e.g., physical webcam, live RTSP, real Edge browser, or GitHub-hosted CI) was not executed here.
- **Unverified**: Prepared for Phase 6B (continuous-video evaluation on real footage).

| # | Teacher concern | Implementation location | Regression tests / evidence | Status | Remaining limitation |
|---|---|---|---|---|---|
| 1 | No data plan | `ml/DATA_PLAN.md`, `ml/results/V2_DATA_PLAN.md` | Documented Roboflow + WCS provenance & licences | Verified | No Nepal-local camera-trap dataset acquired |
| 2 | No manifest / statistics | `ml/data/manifests/`, `ml/scripts/dataset_summary.py` | `ml/tests/test_manifest.py` | Verified | Roboflow per-image site/lighting metadata unavailable |
| 3 | Dataset integrity & leakage | `ml/scripts/validate_dataset.py` | `ml/tests/test_dataset.py`, `test_curation.py` | Verified | Unknown Roboflow provenance cannot prove zero upstream overlap |
| 4 | Undefined accuracy protocol | `ml/EVALUATION_PROTOCOL.md`, `ml/VIDEO_EVALUATION_PROTOCOL.md` | Protocol documents + `ml/results/video_evaluation/VIDEO_EVALUATION_REPORT.md` | Verified | Exploratory video set only (`138.743s`) |
| 5 | No baseline results | `ml/scripts/evaluate_baseline.py`, `evaluate_three_models.py`, `evaluate_video.py` | `ml/results/comparison_v2/COMPARISON.md`, `overall_comparison.csv` | Verified | Still-image + exploratory video benchmarks |
| 6 | Custom training & output | `ml/scripts/train.py`, `ml/notebooks/train_suchana_elephant_v2.ipynb` | `ml/tests/test_train_script.py` | Verified | Trained on Colab T4 (`elephant_v2`) |
| 7 | Model card & weights | `ml/models/elephant_v2/`, `ml/scripts/verify_preservation.py` | SHA256 `f9552c11...` verified | Verified | Small Asian-elephant holdout sample (8 images) |
| 8 | Model selection & fallback | `detector/models.py`, `detector/config.py` | `detector/tests/test_integration_v2.py` | Verified | Requires local `best.pt` restoration |
| 9 | Single-frame false alerts | `detector/logic.py` (`ConfirmationWindow`) | `detector/tests/test_integration_v2.py`, `evaluate_video.py` (`E4` vs `E5`) | Partially verified | Identical FA (`3`) on short exploratory video set; needs longer field footage |
| 10 | Cooldown drops & two-clock mismatch | `detector/storage.py` (`Outbox`), `backend/app/services/events.py` | `detector/tests/test_reliability.py`, `backend/tests/test_api.py` | Verified | Single backend worker required for cross-event cooldown |
| 11 | Backend outage & queue loss | `detector/storage.py`, `detector/worker.py` | `backend/tests/test_delivery_reliability.py` | Verified | POSIX `fcntl` lock targets macOS/Linux |
| 12 | Settings cache & offline freshness | `detector/storage.py` (`SettingsCache.evaluate_authority`) | `detector/tests/test_phase4_lifecycle.py` (30m TTL, clock jump) | Verified | Provisional 30m policy; not field-safety certified |
| 13 | Headless pause crash | `detector/detector.py` (`_PreviewWindow`, `SHOW_PREVIEW`) | `detector/tests/test_phase4_lifecycle.py` | Verified | Physical displayless Linux box not separately tested |
| 14 | Truthful detector status & heartbeat | `detector/state.py`, `backend/app/routes/system.py` | `backend/tests/test_phase4_policy.py` (5s/15s, 6 states) | Verified | Single detector ID `"detector"` in `db.system` |
| 15 | Indefinite camera disable | `backend/app/services/camera_policy.py`, `backend/app/routes/camera.py` | `backend/tests/test_phase4_policy.py` (15m/60m, audit, migration) | Verified | Provisional 15m/60m defaults |
| 16 | Video & RTSP sources | `detector/source.py`, `detector/config.py` (`redact_rtsp_url`) | `detector/tests/test_phase4_lifecycle.py`, synthetic `.mp4` smoke | Partially verified | Physical webcam & live RTSP camera untested here |
| 17 | Edge Web Push compatibility | `web/push.js`, `backend/app/routes/push.py` (`*.notify.windows.com`) | `backend/tests/test_phase5_reliability_security.py`, Playwright Chrome | Partially verified | Real Microsoft Edge unavailable on macOS host |
| 18 | Push subscription cap & ownership | `backend/app/routes/push.py` (`subscription_lock`, cap=5) | `backend/tests/test_phase5_reliability_security.py` | Verified | Single-worker `asyncio.Lock` |
| 19 | Serial Push & crash window | `backend/app/services/notifications.py` (`NotificationWorker`, `reconcile_missing_jobs`) | `backend/tests/test_phase5_reliability_security.py` (5 workers, 429->201) | Verified | At-least-once to Push provider; not exactly-once human display |
| 20 | Login & route rate limiting | `backend/app/services/rate_limit.py`, `backend/app/routes/auth.py` | `backend/tests/test_phase5_reliability_security.py` | Verified | In-memory single-worker; resets on restart |
| 21 | Early upload auth & size guard | `backend/app/services/upload_guard.py`, `backend/app/services/images.py` | `backend/tests/test_phase5_reliability_security.py` (ASGI + 20MP) | Verified | Assumes single-process Uvicorn ASGI |
| 22 | JWT 60-minute lifetime | `backend/app/config.py`, `backend/app/auth/security.py` | `backend/tests/test_phase5_reliability_security.py` (60m + 1440m compat) | Verified | Existing issued tokens remain valid until original `exp` |
| 23 | GitHub Actions CI | `.github/workflows/ci.yml`, `backend/tests/conftest.py` | GitHub-hosted CI run `52480980677` (`success`, MongoDB 7 + Playwright) | Verified | Excludes `.pt`-dependent and Git-ignored-image tests in hosted CI |
| 24 | Regression suite | `backend/tests/`, `detector/tests/`, `ml/tests/` | 204+ tests passing | Verified | — |
| 25 | Documentation & viva readiness | `README.md`, `docs/`, `detector/README.md`, `REVISION_PROGRESS.md` | Updated each phase | Verified | — |
| 26 | Small local commits | Git history on `master` | Logical phase commits, no remote push | Verified | — |
