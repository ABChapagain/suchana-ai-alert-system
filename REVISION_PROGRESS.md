# Teacher review revision progress

Audit date: 2026-12-15 (Asia/Kathmandu). Starting commit: `c22bf2d`.
Initial working tree was clean. No AGENTS.md applies in this repository or its parent paths.
This is a phased revision, **not a completed acceptance checklist**. No custom training or accuracy results are claimed.

## Phase 0 — repository audit

| Area | Observed implementation |
|---|---|
| Structure | `backend/`, `detector/`, `web/`, `ml/`, `docs/`, `scripts/`; root `README.md`, `PROGRESS.md`, `pyproject.toml`. Ignored local environments/tools and runtime artifacts also exist. |
| Backend | FastAPI, Pydantic settings and schemas, async PyMongo; serves REST, authenticated WebSocket, protected images and static web files. Single backend worker required. |
| Frontend | Plain HTML/CSS/native JavaScript modules; no React/Vue, package.json, npm lint/test/build scripts or build requirement. PWA manifest and service worker exist. |
| Database | MongoDB collections for users, settings, detections, alerts, system heartbeat and push subscriptions. Unique event_id and alert detection_id indexes. Images on disk. Compensating writes rather than transactions. |
| Detector | OpenCV webcam inference in main loop; network worker for settings, heartbeat and upload; separate preview transport thread. Memory queue holds one waiting event plus one in-flight event. |
| Model | Missing configured `model/best.pt` falls back by default to COCO YOLO11n. Local ignored `detector/model/yolo11n.pt` exists. Elephant class resolved by model names. No custom weights found. |
| ML | `ml/scripts/train.py`, `validate_dataset.py`, empty train/val/test image/label directories, dataset YAML/example, README and unexecuted Colab notebook. No manifest, data plan, baseline evaluator, metrics or model card before revision. |
| Tests | pytest backend API/failure/push/web tests, isolated temporary MongoDB, Chrome workflow via Playwright, detector gate and HTTP client tests. ML validation has no tests. |
| Web Push | Derived VAPID key, endpoint host allowlist, SHA256 endpoint ID upsert, admin delivery, 404/410 cleanup. Sync webpush runs in a threadpool but subscriptions are awaited serially. |
| Authentication | Argon2 passwords, HS256 JWT with issuer/audience/expiry checks and existing admin lookup; detector API key. Default JWT lifetime 1440 minutes. No login throttle. |
| Heartbeat | Every 10 seconds; backend expires after 45 seconds. Monitoring boolean, model and source recorded. Visible dashboard refresh every 15 seconds. No explicit lifecycle state. |
| Cooldown | Detector uses monotonic frame time and marks after memory enqueue. Backend separately checks detection created_at against server arrival time under asyncio.Lock. UUID retries return existing record. |
| Camera control | Persistent boolean camera_enabled; any admin can disable without reason/expiry. Preview endpoint renews a six-second permission lease controlling inference. |
| Sources | Only integer camera_index passed to VideoCapture. No video/RTSP CLI or source abstraction. Failed reads retry webcam. |
| CI | No tracked GitHub workflow. Existing local pytest/ruff and optional Chrome checks. |
| Git history | Three commits: `b2e7d88` initial system, `89b8c6f` mobile-to-web migration, `c22bf2d` alerts/live preview update. No uncommitted user changes at audit start. |

### Failure causes found in code

1. **Six-second outage:** `detector/preview.py` renews enabled_until only after a successful backend response. `detector/detector.py` releases capture when it expires. Settings caching in NetworkWorker cannot prevent this independent shutdown path.
2. **Headless pause crash:** `cv2.destroyAllWindows()` runs unconditionally on pause and in finally, even with show_preview=false. Headless OpenCV can throw here. This is a code finding; a physical headless-camera reproduction has not been run.
3. **Stale online display:** a crash leaves the last heartbeat fresh for up to 45 seconds, plus dashboard polling delay. Graceful shutdown sends monitoring=false, which still counts as online. Paused/source-unavailable/error states are indistinguishable.
4. **Lost follow-up alerts:** frame-time cooldown can expire while backend arrival-time cooldown has not, because delivery latency varies. Backend returns 429 and ApiClient explicitly treats all 4xx, including 429, as nonretryable. The worker drops the event. Detector tests currently assert this incorrect 429 policy. The reported 30–45% frequency has not been independently measured.
5. **Queue loss:** memory queue is not durable; transient retries stop at five attempts. EventGate eligibility/mark is not synchronized, although currently called on the main thread. Backend locking already exists but does not fix the two-clock cooldown mismatch.
6. **Permanent pause:** camera route persists a boolean with last updater only; no duration, reason, expiration or audit history.
7. **Edge:** backend allows only one exact Windows push host; other Windows notification hosts are rejected. Frontend passes the VAPID string directly and hides error details. Uint8Array conversion and provider validation need tests; actual Edge subscription has not been tested.
8. **Push limits/performance:** endpoint upsert already deduplicates, but lacks a per-user cap and permits replacement of endpoint ownership. Sending awaits each subscription sequentially.
9. **Security:** no request throttling; JWT defaults to 24 hours. Image byte/pixel limits, decoding and safe generated filenames already work, but multipart parsing precedes endpoint byte checks.
10. **Training output:** train.py uses relative output, name=train and exist_ok=false; reruns increment directories. Notebook duplicates this behavior. No dataset is available to train/evaluate honestly.

### Existing partial implementations to preserve

UUID/idempotency and database uniqueness; backend event lock; actual-image validation and 5 MiB upload checks; expired JWT rejection; heartbeat timeout; in-memory last-known valid confidence/cooldown; threaded networking; retry IDs; source-read retries; Web Push signing, endpoint deduplication and stale cleanup; single-class dataset validator and training scaffolding. None substitutes for completed model work.

## Revision tracking

| Phase / teacher issue | Severity | Planned fix | Status | Required verification |
|---|---|---|---|---|
| 0 audit | High | Inspect architecture/history/tests before edits | Complete | Baseline pytest/ruff |
| 1 no data plan | Critical | Source/licence review, Nepal/Asian focus, negative and group-split plan | Complete | Source references and plan review |
| 2 no manifest/statistics | Critical | Real-record CSV, schema, calculated summary | Complete; 3,713 raw records inventoried | Empty/positive/negative/unknown manifest fixtures |
| 3 dataset integrity | High | Extend existing validator with manifest/group leakage checks | Complete tooling; raw sources audited with reported failures | Invalid boxes, missing labels/files, hashes, split/group overlap |
| 4 undefined accuracy | High | Detection and event evaluation protocol | Pending | Defined denominators, thresholds and comparison protocol |
| 5 no baseline results | Critical | COCO elephant-only evaluation on frozen test data | Pending; data unavailable | Class remapping and real held-out evaluation |
| 6 custom training/output | Critical | Fix existing script and notebook; deterministic output | Scaffold only; data unavailable | Fast config/path tests, actual training once data approved |
| 7 model card/weights | Critical | Honest card, measured comparison and artifact checksum | Pending; training unavailable | Verify actual run/artifact provenance |
| 8 model selection | High | Explicit baseline mode; custom default after training | Partial configurable model path | Missing custom weights must fail explicitly |
| 9 single-frame alerts | High | Testable 3-of-5 gate | Pending | 1/2/3 hits, low confidence, reset |
| 10 cooldown drops | Critical | Atomic durable enqueue; resolve two-clock cooldown, retry semantics | Partial backend lock/UUID | Boundary 0/29.9/30/30.1, concurrent attempts, jitter |
| 11 backend outage | Critical | SQLite durable queue and independent retry worker | Pending | Outage >6s, restart recovery, backoff/idempotency |
| 12 settings cache | High | Persist validated last-known-good settings | In-memory only | Invalid settings, backend failure, restart |
| 13 headless pause | Critical | Explicit states; GUI calls guarded | Pending | Fake headless capture pause/resume, shutdown |
| 14 truthful status | High | Explicit heartbeat states and shorter timeout | Partial heartbeat | Timeout, shutdown, pause/source-unavailable UI |
| 15 indefinite disable | High | Timed pause/reason/actor and audit log | Pending | Expiration and visible warning |
| 16 video/RTSP | High | Source wrapper and CLI/reconnect | Pending | File EOF, webcam and RTSP reconnect tests |
| 17 Edge subscription | High | Typed VAPID bytes, provider support, useful errors | Partial Web Push | Helper tests and real Chrome/Edge subscription |
| 18 push cap | High | Configured cap, ownership-safe upsert/indexes | Partial dedup/stale cleanup | Cap races, duplicate endpoint, 404/410 |
| 19 serial push | Medium | Bounded concurrent thread offload | Pending | Max concurrency and isolated failures |
| 20 throttling | High | Configurable login/sensitive-route rate limits | Pending | 429, expiry, independent clients |
| 21 upload protection | High | Earlier request bounds; preserve image validation | Partial | Oversized streamed/multipart input and existing image tests |
| 22 JWT lifetime | Medium | Default/config example 60 minutes | Partial expiry checks | Expired tokens and default configuration |
| 23 CI | High | Backend/ML checks and suitable static frontend checks | Pending | Workflow actually run; no training in CI |
| 24 regressions | High | Add teacher reproductions to existing suite | Pending | Full suite, ruff, browser/static checks |
| 25 documentation | Medium | Update architecture, commands and feedback mapping | Pending | Commands consistent with final implementation |
| 26 small commits | Medium | Local phase commits, no remote push | In progress | Clean diffs and commit history |

## Exact planned file changes

First implementation batch (documentation, before runtime changes): add `ml/DATA_PLAN.md`; update this progress file and link the plan from `ml/README.md`. Next batch: add `ml/data/manifests/dataset_manifest.csv`, `ml/data/manifests/README.md`, `ml/scripts/dataset_summary.py`, `ml/results/dataset_summary.json`; extend `ml/scripts/validate_dataset.py`; add `ml/tests/test_dataset.py`; update `pyproject.toml` test discovery.

Subsequent ML work: add `ml/EVALUATION_PROTOCOL.md`, `ml/scripts/evaluate_baseline.py`, `ml/results/baseline/README.md`, `ml/models/elephant_v1/MODEL_CARD.md`, `ml/data.yaml`; modify `ml/scripts/train.py`, `ml/notebooks/train_elephant_yolo.ipynb`, `ml/README.md`. Metrics and best.pt only after real evaluation/training.

Detector work: modify `detector/logic.py`, `detector/config.py`, `detector/detector.py`, `detector/worker.py`, `detector/preview.py`, `detector/api_client.py`, `detector/.env.example`, `detector/README.md`, `detector/tests/test_logic.py`, `detector/tests/test_api_client.py`; add `detector/event_queue.py`, `detector/source.py`, `detector/state.py`, `detector/tests/test_queue.py`, `detector/tests/test_worker.py`, `detector/tests/test_lifecycle.py`.

Backend work: modify `backend/app/config.py`, `backend/app/main.py`, `backend/app/database.py`, `backend/app/schemas/requests.py`, `backend/app/services/events.py`, `backend/app/routes/camera.py`, `backend/app/routes/system.py`, `backend/app/routes/push.py`, `backend/app/routes/auth.py`, `backend/app/routes/detections.py`, `backend/.env.example`; add `backend/app/services/rate_limit.py`; extend `backend/tests/test_api.py`, `backend/tests/test_failures.py`, `backend/tests/test_push.py`, `backend/tests/test_web.py` and fixtures where necessary.

Web/quality work: modify `web/push.js`, `web/monitor.js`, `web/app.js`, `web/index.html`, `web/style.css` only for required controls/status, and `scripts/check.cjs`; add a small JS helper test harness and `.github/workflows/ci.yml`. Update `README.md`, `docs/architecture.md`, `docs/api.md`, `docs/testing.md`, `docs/database.md`, `docs/viva.md` after implementation. No frontend framework migration is needed.

## Verification log

- Phase 0: `backend/.venv/bin/pytest -q` — **31 passed**, 2 dependency deprecation warnings, 19.34s; includes isolated MongoDB and existing Chrome workflow. No tests skipped.
- Phase 0: `backend/.venv/bin/ruff check backend detector scripts ml/scripts` — **All checks passed**.
- No npm scripts exist; npm lint/build are not applicable to the current static frontend. CI must accommodate its actual architecture.
- Phase 1: inspected candidate source pages; no dataset downloaded, permission inferred, weights trained or metrics invented. Training/evaluation remain blocked by absence of approved annotated data.
- Phase 1 verification: `backend/.venv/bin/pytest -q` — **31 passed**, 2 dependency deprecation warnings, 14.61s. Ruff and `git diff --check` passed. Changes are documentation only.
- Phase 0 local commit: `dbb3382` (`docs: record teacher review repository audit`). Phase 1 is a separate data-plan commit; nothing pushed remotely.

## Phase 2 — manifest and actual inventory summary

Added the header-only manifest and field documentation, a shared CSV reader, and the summary CLI. Unknown metadata remains explicit; malformed schemas/values fail rather than producing misleading zero counts. Optional provenance columns include video, frame, timestamp, original hash, review and permission reference. No dataset rows or performance metrics were invented.

- `backend/.venv/bin/pytest -q`: **42 passed**, 2 dependency deprecation warnings, 15.62s (11 new manifest/summary tests).
- `backend/.venv/bin/python ml/scripts/dataset_summary.py`: generated `ml/results/dataset_summary.json` from the actual empty manifest, all counts zero.
- `backend/.venv/bin/ruff check backend detector scripts ml/scripts ml/tests`: passed; `git diff --check`: passed.
- A broader `ruff check ... ml` additionally inspected the unchanged training notebook and found **9 pre-existing import/style errors**. They are outside Phases 2–3 and remain for the training/notebook batch. No claim of repository-wide notebook lint cleanliness is made.

## Phase 3 — dataset validation

Extended the existing validator rather than replacing its training interface. The CLI now checks the manifest by default; `validate(root)` remains a file/label-only compatibility call, and `validate(root, manifest)` adds full inventory/group checks. Documented this distinction; training changes remain in Phase 6.

Checks now cover nested image/label paths, missing and unreadable files, class/coordinate/box validation, empty negative labels, orphan labels, exact duplicate SHA256 hashes, ambiguous stems, unique manifest IDs/paths, complete inventory coverage, annotation/presence consistency, split/path overlap, and source-qualified site/camera/event/video leakage. Known original-asset hashes cannot cross splits. Unknown group metadata and near-duplicates still need manual review; permissions are not certified by the script.

- `backend/.venv/bin/pytest ml/tests -q`: **56 passed** (11 Phase 2 and 45 Phase 3 cases), 0.31s.
- `backend/.venv/bin/pytest -q`: **87 passed**, 2 existing dependency deprecation warnings, 15.58s. Existing MongoDB/Chrome/backend/detector tests pass; no skips.
- `backend/.venv/bin/ruff check backend detector scripts ml/scripts ml/tests`: **All checks passed**. Unchanged notebook's 9 broader-lint findings remain as recorded in Phase 2.
- `git diff --check`: passed.
- `backend/.venv/bin/python ml/scripts/validate_dataset.py ml/dataset`: expected exit **1**, with three empty splits and an empty-manifest error. This is an intentional data-readiness rejection, not a failing test or a validated dataset claim.
- Summary CLI tested from a different working directory, with custom paths, and via module invocation. Malformed input exits nonzero without replacing existing summary output.

Scope: Phases 2 and 3 only. No data acquired, training/evaluation run, detector/backend/frontend behavior changed, or remote push performed. Local Phase 2 commit: `ee412b1`; Phase 3 is a separate validation commit. Phases 4 onward remain pending.

## Public dataset revision — Phase 2/3 follow-up

The student will use public datasets and has no elephant-camera access. Updated DATA_PLAN.md to make the three specified Roboflow projects and WCS Camera Traps the current **planned** sources. Checked the public pages: all three Roboflow licences display CC BY 4.0; Dikshita lists Asian/African classes; WCS identifies CDLA permissive. No source has been incorporated, no counts/ratios/sites inferred, and WCS was not downloaded. Earlier source candidates are superseded by this acquisition plan.

The existing Phase 2 manifest, field documentation and summary script are retained. All 15 required columns remain supported. Added optional `source_group` metadata. The generated summary still contains zero counts from the actual header-only CSV, not planned dataset sizes or performance figures.

Extended Phase 3 validation: known source groups must stay in one split; if any unknown-site row has no documented group, the entire source must stay in one split, including known-site rows. Unknown site plus unknown source fails validation. Project versions must retain one source ID. Documented that exported Roboflow splits are not automatically independent, and synthetic per-image group IDs cannot establish independence. Existing label/file/hash/event/site checks remain in place.

Created Git-ignored raw intake directories: `ml/data/raw/roboflow/primary/`, `species/`, `night/`. Place unmodified ZIPs there with original filenames; import is next, training is not authorized. Only directory placeholders are tracked.

Verification:
- ML tests: **65 passed** (9 new source-group cases).
- Complete suite: `backend/.venv/bin/pytest -q` — **96 passed**, 2 existing dependency deprecation warnings, 22.10s; no skips.
- `backend/.venv/bin/ruff check .` — **All checks passed**, including the notebook. Fixed the previously recorded notebook import/style issues only; no cells executed or training settings changed.
- Summary regenerated from the manifest; zero records.
- Empty-dataset validation still intentionally exits 1 with three empty splits and an empty-manifest error.
- `git diff --check` passed; confirmed intake ZIP paths are ignored by Git.

No training, model evaluation, new metrics, data downloads or remote push performed. All later implementation phases remain pending.

## Raw Roboflow dataset inspection — 2026-12-16

Used all three existing ZIPs in `ml/incoming/` without modifying or moving them. Metadata revealed swapped filenames: `roboflow_elephant_asian_african.zip` is the generic 3,280-image Elephant Detection export; `roboflow_elephant_main.zip` is the 348-image African/Asian-labelled export. The night ZIP has 85 images. Extracted separate stable folders `elephant_main`, `asian_african`, `night` under `ml/data/raw/roboflow/`. ZIPs/raw downloads remain Git-ignored. Every unique extracted member was independently verified byte-for-byte against its ZIP, and final ZIP SHA256 values match those recorded before extraction; see `ml/results/integrity_report.json`.

All three exported data.yaml files state CC BY 4.0; exported fork/version URLs and public upstream project URLs are retained separately. DATA_PLAN.md now marks these sources incorporated **into raw inspection**, not approved for training. WCS remains planned and undownloaded.

Manifest: 3,713 actual image records, 5,037 annotation rows, 3,155 positive-labelled images and 558 empty-label images. Species source provides 151 Asian-labelled and 197 African-labelled images. Generic/night species and all per-image country/site/camera/event/time-of-day/IR/thermal fields remain unknown where unavailable. Added original_class/target_class/original_split/final_split; all final splits remain unknown. No raw class IDs rewritten. Presence counts describe imported annotations, including pending review, not independently verified detection truth.

Findings: generic source has 65 polygon-shaped rows in 30 files mixed with boxes; species source has 36 out-of-image boxes; night has 2 out-of-image boxes and no val/test images. Raw files-only validator exits 1 with 65, 36, 4 issues respectively. Source-filtered manifest validation exits 1 with 3,016, 349, 4 issues, including conservative source-isolation failures. Full errors and per-row evidence are saved; none silently ignored or fixed.

No byte-identical or RGB pixel-identical image duplicates across 3,713 records. Perceptual comparison found 37,563 candidate pairs (289 across sources; 17,220 across original split names). Six cross-source pairs were visually reviewed and show reused photographs; five cross original split boundaries. These six are confirmed visual reuse, not a claim that all hash candidates are duplicates. Filename analysis reports 48 generic-source basename families (25 cross splits), six generic video-like families crossing splits, and two night video-like families (16 and 69 frames) confined to train. All READMEs say no export augmentation; previous upstream augmentation remains unknown. No duplicates removed.

Read `ml/results/DATASET_INSPECTION.md` for the required comparison table, all twelve answers and merge/split proposal. Preserve supplied splits as provenance but rebuild final group-safe assignments only after curation. The species source is not an independent test set as-is. No `ml/data/processed/elephant_v1/` was created.

Verification:
- `backend/.venv/bin/pytest ml/tests -q`: **85 passed** (20 new inspection cases).
- Complete `backend/.venv/bin/pytest -q`: **116 passed**, 2 existing dependency deprecation warnings, 20.00s, no skips.
- `backend/.venv/bin/ruff check .`: passed, including notebook.
- `git diff --check`: initially caught CSV CRLF line endings; fixed the generated CSVs and generator to use LF, then passed.
- Raw extraction checks cover path traversal, conflicting repeated ZIP entries, immutable existing files, source identity from metadata, source class preservation, decoded pixel duplicates, transformed-image hash candidates, polygon findings and unassigned final splits.

No model training, baseline evaluation, accuracy metrics, final merge, annotation edits or remote push. Stop point: inspection and proposed curation/split strategy delivered for review.

## Data curation, validation fix, and WCS test-set investigation — 2026-12-17

- **Roboflow curation (`ml/data/processed/elephant_v1/`, `seed=42`, target 15% val):**
  - Curated `3,713` images (`3,154` train, `559` val, `0` quarantined) across `2,268` image groups (`216` cross-source related groups, `6` visually confirmed cross-source duplicate groups, `0` groups crossing train/val boundaries; `36,692` low-confidence perceptual-hash pairs retained for reporting rather than forced into groups).
  - Annotations (`5,037` rows): `4,934` valid, `65` polygon rows deterministically converted to enclosing YOLO boxes (primary source), `38` tiny boundary overruns (`<=0.0001` norm and `<=0.1` px: `36` species, `2` night) corrected, `0` quarantined, `0` unresolved.
  - Species (`processed_manifest.csv`): `151` `asian_elephant` (`128` train / `23` val), `197` `african_elephant` (`168` train / `29` val), `2,807` `unknown` (`2,415` train / `392` val), `558` `none` negatives (`443` train / `115` val). Night source: `85` images (`69` train / `16` val); per-image day/night/IR and site/camera metadata are unavailable for Roboflow and are not fabricated.
  - Frozen manifests (`train_manifest.csv`, `val_manifest.csv`, `processed_manifest.csv`, `image_groups.csv`) recorded with SHA256 hashes in `ml/results/curation_split_summary.json`.
- **Processed dataset validation fix (`ml/scripts/validate_dataset.py`):**
  - Previous failures on `elephant_v1` were caused by: (1) hardcoded 3-split requirement (`test: no images`) when `elephant_v1` is intentionally train/val-only; (2) `annotation_status` checking only `"reviewed"` and rejecting `"curated"`; and (3) `source-group fallback` ignoring `group_id` when `source_group` is `unknown`.
  - Added `--allow-missing-test` (which validates `train`/`val` and reports `test` as pending without suppressing errors), accepted `annotation_status in {"reviewed", "curated"}`, and enforced cross-split isolation on `group_id`. Added regression tests in `ml/tests/test_curation.py`.
  - Re-ran `validate_dataset.py ml/data/processed/elephant_v1 --allow-missing-test --files-only` and `--manifest ml/data/manifests/processed_manifest.csv`: both exited **0** with **0 issues** (pending external test split reported separately).
- **WCS Camera Traps metadata investigation (`ml/results/WCS_TESTSET_PLAN.md`):**
  - Inspected official LILA BC metadata (`1,369,991` image records, **0 images downloaded**). Found `elephas maximus` (ID `149`: `325` labelled, `193` boxed across `117` seq / `71` loc, `idn`; `21` boxed in official `test`) and `loxodonta africana` (ID `90`: `13,394` labelled, `4,744` boxed across `1,245` seq / `292` loc, `ken`/`tza`; `302` boxed in official `test`), plus `34,844` `empty` and `2,584` confusable bovid (`bos taurus`, `syncerus caffer`) official `test` candidates.
  - Proposed external test subset (~200–250 boxed positives + ~300–400 official `test` negatives; ~75–260 MB) kept strictly out of training. WCS metadata lacks day/night/IR attributes and continuous monitoring duration, so hourly/daily false-alarm rates cannot be claimed from WCS still/burst frames.
- **Evaluation protocol (`ml/EVALUATION_PROTOCOL.md`) & `ml/DATA_PLAN.md`:**
  - Documented frame-level detection metrics (precision, recall, mAP@0.5, mAP@0.5:0.95, negative FPR) separately from sequence/video event metrics (event recall, false alarms per monitoring hour/day, alert latency) and fair COCO-baseline vs custom-model comparison rules.
- **Verification:**
  - `backend/.venv/bin/ruff check .`: **All checks passed**.
  - `backend/.venv/bin/pytest -q`: **134 passed**, 2 existing dependency deprecation warnings; no skips.
  - No baseline evaluation, custom YOLO training, WCS image downloads, or remote pushes performed.

## Phase 4–5 — Final `elephant_v1` dataset, WCS download, and COCO YOLO11n baseline — 2026-12-17

- **Batch A (Roboflow QC & rebuild, `ml/scripts/curate_dataset.py`):**
  - Verified largest group (`984` images) is `frame4338_to5791_broadcast_sequence` (all in `train`).
  - Stronger RGB check on `189` cross-split uncertain pairs found video-clip near-duplicates; relaxed grouping to `dHash<=6`, `aHash<=6`, `RGB MAE<=12/255` (`2,016` groups, `0` cross-split groups, `50` low-similarity uncertain pairs crossing `train`/`val`).
  - Visual QC of the `558` Roboflow empty-label negatives (`506` train, `52` val) showed mostly indoor/human/non-wildlife background images rather than verified wildlife negatives.
- **Batch B (WCS download & QC, `ml/scripts/prepare_wcs_testset.py`):**
  - Selected `618` WCS images (`193` Asian, `100` African, `200` empty, `75` cattle, `50` buffalo; `seed=42`, `CDLA-Permissive`). Downloaded/decoded `611` (`272.55 MB`; `7` failed HTTP fetches), `0` QC exclusions, `0` exact/pixel/perceptual-hash overlap with Roboflow `train`/`val`.
- **Batch C (Final dataset & 3-split validation, `ml/scripts/build_final_dataset.py`):**
  - Built `ml/data/processed/elephant_v1/` (`3,154` train / `559` val / `611` test = `4,324` total) with frozen manifests (`test_manifest.csv` SHA256 `02ca798f499d74f1b6d090c779a7f765454b55ee5a20d4da15d7cfc778b97992`, `processed_manifest.csv` SHA256 `fd7e783402e6314786d0f17cbf2a25fa73f3f7fbb658917661b8b821b08a9657`).
  - `validate_dataset.py ml/data/processed/elephant_v1 --manifest ml/data/manifests/processed_manifest.csv` (all 3 splits, no `--allow-missing-test`): **0 issues**.
- **Batch D (COCO YOLO11n baseline, `ml/scripts/evaluate_baseline.py`):**
  - Evaluated `detector/model/yolo11n.pt` (COCO class `20` `elephant` -> `0`) at `val`-selected `conf=0.35`, `imgsz=640` on frozen `test` (`n=611`): Precision `0.7682`, Recall `0.3152`, mAP@0.5 `0.4095`, mAP@0.5:0.95 `0.3059`, Negative FPR `0.0660` (`21/318`).
  - Subgroups: Asian (`n=193`) Recall `0.2257`, mAP@0.5 `0.3938`; African (`n=100`) Recall `0.4577`, mAP@0.5 `0.5733`; Empty (`n=198`) FPR `0.0000`; Cattle (`n=70`) FPR `0.0857`; Buffalo (`n=50`) FPR `0.3000`; Official WCS `test` subset (`n=439`) mAP@0.5 `0.4547`; WCS sequence-level recall `0.3602` (`76/211`).
- **Disclosures:** No Nepal camera-trap images obtained; WCS Asian elephants are from Indonesia; Roboflow site/event/day/night/IR metadata unavailable; continuous-monitoring hourly/daily false-alarm rates pending video; custom YOLO11n training NOT run yet.

## Phase 6 — Custom YOLO11n training preparation (Colab GPU ready) — 2026-12-17

- **Training readiness check:**
  - All 4 manifest SHA256s verified; `validate_dataset.py` 3-split validation passed with **0 issues**.
  - Disclosed that `g-064c4423ef2c3913` (`984` frames) represents `31.20%` of `train` (`3,154` images), `50` low-similarity uncertain pairs cross `train`/`val` (`40` distinct `val` images), and visual QC of WCS/Roboflow negatives & boxes was sampled (`16` images per sheet) rather than 100% exhaustive visual review. Preserved frozen `elephant_v1` unchanged.
- **Reproducible training script (`ml/scripts/train.py`):**
  - Extended to validate `train`/`val` only, verify single class `{0: 'elephant'}`, reject missing weights/data or existing run directories unless `--resume`, and record `training_config.json`, dependency versions, manifest/weights SHA256s, duration, and `val` metrics (`ml/tests/test_train_script.py` added).
- **Portable Colab package (`ml/scripts/export_colab_package.py`):**
  - Exported `ml/exports/suchana_elephant_v1_training.zip` (`360.14 MB`, SHA256 `8e2d83c5aa75a0af6d7ec2f3d2a6c8583acec24adc6b08872351f2f19cbb92a0`) with `3,154` train + `559` val images/labels, portable `data.yaml`, manifests, scripts, configs, docs, and `yolo11n.pt` (`0ebbc80d...`). Verified zero test files, secrets, or macOS paths; added `ml/exports/` to `.gitignore`.
- **Colab notebook & beginner guide:**
  - Created 19-section `ml/notebooks/train_suchana_elephant_v1.ipynb` (GPU check, Drive persistence under `MyDrive/Suchana/`, checksum checks, optional smoke test, 100-epoch run, `last.pt` resume, results ZIP packaging) and `ml/COLAB_TRAINING_GUIDE.md`.
- **Custom evaluation, comparison & model card:**
  - Created `ml/scripts/evaluate_custom.py` (verifying class `0 == 'elephant'`, comparing at fixed `conf=0.35` and `val`-selected threshold, reusing `evaluate_baseline.py` metrics), `ml/scripts/compare_models.py`, and `ml/models/elephant_v1/MODEL_CARD.md` (with `[PENDING]` placeholders; no fabricated metrics).
  - Local GPU training was NOT run on Mac; Colab GPU execution remains pending user run.

## Phase 7 — Custom `elephant_v1` evaluation & comparison — 2026-12-17

- **Training evidence extracted (`ml/models/elephant_v1/`):**
  - Safely extracted `suchana_elephant_v1_training_results.zip` (`39` files). Verified `best.pt` (`3aa6e702...`), `last.pt` (`105b460e...`), `yolo11n.pt` (`0ebbc80d...`), `train_manifest.csv`, `val_manifest.csv`, `results.csv` (`95` epochs, early stopped with `patience=20`, best epoch `75`, `5,562.89 s` on Tesla T4), and single class `{0: 'elephant'}`.
  - Internal Roboflow `val` (`n=559`, `1,265` instances): Precision `0.8468`, Recall `0.7549`, mAP@0.5 `0.8266`, mAP@0.5:0.95 `0.4512`.
- **Independent WCS external test evaluation (`ml/scripts/evaluate_custom.py`, `n=611`):**
  - At `val`-selected `conf=0.50`: Precision `0.5000`, Recall `0.3125`, F1 `0.3846`, mAP@0.5 `0.3144`, mAP@0.5:0.95 `0.1838`, Negative FPR `0.2610` (`83/318`).
  - At fixed `conf=0.35`: Precision `0.4513`, Recall `0.3777`, F1 `0.4112`, mAP@0.5 `0.3144`, mAP@0.5:0.95 `0.1838`, Negative FPR `0.3270` (`104/318`).
  - Subgroups (`0.35` / `0.50`): Asian recall `0.3363` / `0.2699` (mAP@0.5 `0.4901`); African recall `0.4437` / `0.3803` (mAP@0.5 `0.6157`); Empty FPR `0.1162` / `0.0606`; Cattle FPR `0.6714` / `0.6000`; Buffalo FPR `0.6800` / `0.5800`; Official WCS `test` mAP@0.5 `0.2465`; Sequence-level recall `0.4645` / `0.3981`.
- **Comparison & recommendation (`ml/scripts/compare_models.py`, `ml/results/comparison/`, `ml/models/elephant_v1/MODEL_CARD.md`):**
  - Generated `baseline_vs_custom.json`, `COMPARISON.md`, `overall_comparison.png`, and `subgroup_comparison.png`.
  - **Recommendation:** Do **not** integrate `elephant_v1` into the live detector yet. While elephant-only mAP@0.5 improved (`0.5394` vs `0.4623`), training on Roboflow's indoor/human negatives caused severe false-positive regression on cattle (`60%–67%`) and buffalo (`58%–68%`). Keep COCO `yolo11n.pt` as baseline until `elephant_v2` is trained with WCS `train`-split wildlife hard negatives.

## Phase 8 — `elephant_v2` dataset improvement & fresh holdout — 2026-12-17

- **Preserved `elephant_v1`:** All `v1` manifests, `611`-image historical `v1` benchmark, `best.pt`, and `MODEL_CARD.md` remain 100% untouched.
- **WCS availability & holdout reservation (`ml/results/V2_DATA_PLAN.md`, `ml/scripts/prepare_v2_wcs_data.py`):**
  - Excluded all `153` locations and `509` sequences in historical `v1` test. Remaining WCS has `0` boxed `elephas maximus` (`16` unboxed across `7` seq / `7` loc), `4,442` boxed `loxodonta africana`, `19,809` `bos taurus`, `5,108` `syncerus caffer`, and `556,615` `empty`.
  - Reserved `118` disjoint WCS locations for the fresh `v2` holdout BEFORE selecting `v2` train/val, then downloaded `1,254` WCS images (`514.78 MB`; `36` failed HTTP fetches; `0` QC exclusions; `0` SHA256/pixel overlap with `v1`).
- **Built `ml/data/processed/elephant_v2/` (`ml/scripts/build_v2_dataset.py`, `4,066` images):**
  - `train` (`2,974` images): `2,293` Roboflow (`1,787` positive, `506` negative; `984`-frame broadcast sequence `g-064c4423ef2c3913` temporally subsampled `1-in-8` to `123` frames, excluding `861`) + `681` WCS (`119` `african_elephant`, `199` `empty`, `179` `cattle`, `109` `buffalo`, `29` `eland`, `25` `rhino`, `21` `oryx` across `308` locations / `679` sequences).
  - `val` (`709` images): `519` Roboflow (`467` positive, `52` negative; `40` `val` images from the `50` cross-split uncertain pairs quarantined, reducing cross-split uncertain pairs to `0`) + `190` WCS (`31` `african_elephant`, `47` `empty`, `48` `cattle`, `41` `buffalo`, `9` `eland`, `9` `oryx`, `5` `rhino` across `77` locations / `190` sequences).
  - `test` (`383` fresh holdout images across `118` locations / `378` sequences): `100` `african_elephant`, `149` `empty`, `58` `cattle`, `50` `buffalo`, `26` `eland`. **Blocker:** `0` boxed Asian elephants remain in WCS; fresh Asian-elephant holdout evaluation requires either annotating the `16` unboxed WCS `elephas maximus` images or acquiring an external Asian-elephant dataset.
- **Validation & checks:**
  - `validate_dataset.py ml/data/processed/elephant_v2 --manifest ml/data/manifests/v2_processed_manifest.csv`: **0 issues**.
  - Zero WCS location/sequence overlap across `v1` test, `v2` train, `v2` val, and `v2` test.
  - Proposed `v2` training config: start from COCO `yolo11n.pt` (`0ebbc80d...`) with identical hyperparameters (`epochs=100`, `patience=20`, `imgsz=640`, `batch=16`, `seed=42`, `cos_lr=True`). No `v2` training run executed yet.

## Codex recovery audit — 2026-12-19 (partial; training readiness blocked)

- HEAD verified as `06917d5`; preceding handover commits present. Inherited exporter modifications and untracked Asian review/QC artifacts preserved. No relevant running Python preparation/export process found.
- Existing v2 ZIP CRC verified with `ZipFile.testzip()` (no failures); actual size 582741532 bytes; SHA256 `f92c4b994ef0160b3c33239c4d0c379db57a770282b677c51c23d058d6daa272`. This verifies archive integrity, not full package/manifest consistency or licensing.
- All 15 Asian review images decoded using Pillow and matched source_metadata.csv SHA256 values. Existing summary reports 6 locations / 6 sequences, no download failures. Annotation and independent overlap verification remain pending. Existing annotation README incorrectly says 16 images / 7 locations.
- QC has 27 candidates: 1 Roboflow/holdout, 9 WCS train-val/historical test, 8 holdout/historical test, 9 WCS train-val/holdout. Resolution evidence not established; training integrity remains blocked pending review.
- Corrected QC generator so list position does not confer visual-review status. Existing generated CSV is inherited evidence and has not been regenerated; its 64 sampled-review flags are unverified.
- Recovery/Asian review/leakage investigation: partially completed. Systematic visual QC and freeze: blocked pending candidate adjudication. ZIP: exists, CRC/checksum verified, full audit pending. V2 notebook/evaluation preparation: not completed by Codex. No training, evaluation, integration, downloads or pushes performed.

## Focused V2 QC batch — 2026-12-19

- Original 27 pairs: inspected composite; 10 unrelated, 17 uncertain, 0 confirmed duplicates/related pairs. Detailed decisions and metadata: `ml/results/v2_perceptual_match_review.csv`; numbered comparisons: `ml/results/v2_qc/pair_review/`. No exclusions or dataset changes; uncertain training/test pairs block training.
- Expanded all-v2 cross-split dHash<=6 AND aHash<=6 scan: 13 candidates, 3 additional train/val candidates pending review (`v2_cross_split_hash_scan.json`). Earlier cross-source script omitted this WCS train/val comparison.
- Verified all 8 recorded v1/v2 manifest hashes, all 8,390 image-file and source-specific pixel checksums (0 mismatches). Compared 73 tracked historical model/evaluation files to `1a31d00` (0 differences); v1 best/last weights match returned training archive. No cross-boundary exact/pixel hash or known site/event intersections. Unknown metadata cannot establish isolation.
- Counts from disk/manifests/labels: train 2974 (1906 positive /1068 negative), val 709 (498/211), holdout 383 (100/283). Full source/species/role/location/sequence counts in `v2_recovery_verification.json`. No manifests regenerated.
- Corrected generator and inherited review outputs: all 1254 WCS rows pending human visual review. Added regression test. Asian annotation guide corrected to 15 images /6 locations /6 sequences; labels remain pending and outside holdout.
- Commands: `backend/.venv/bin/python -m pytest -q`: 140 passed, 2 dependency deprecation warnings; earlier targeted `pytest ml/tests -q`:108 passed (before added regression). `backend/.venv/bin/ruff check .`: passed after inherited import formatting fix. `detector/.venv/bin/python ml/scripts/validate_dataset.py ml/data/processed/elephant_v2 --manifest ml/data/manifests/v2_processed_manifest.csv`: 0 issues. `git diff --check`: passed.
- Detector environment lacks ijson for QC imports; broader scan successfully used backend environment. Initial naive pixel audit omitted Roboflow dimensions prefix; corrected to original hashing conventions, yielding 0 discrepancies.
- Existing training ZIP unchanged; this batch does not require regeneration, but unresolved leakage prevents training approval. Notebook/training/evaluation/integration/push not performed. Inherited exporter changes remain outside this focused commit.

## Local human dataset review tool — 2026-12-19

- Added `ml/tools/dataset_reviewer/`: standard-library Python 3.11+ localhost server and browser canvas UI, independent of production app/MongoDB. No runtime dependencies or external resource requests. Bind `127.0.0.1:8765`; allowlisted image paths, localhost Host validation and per-session POST token.
- Actual schemas loaded: 30 pair records (20 pending, preserving 10 inherited unrelated decisions), 15 Asian images, 1254 WCS records. Pair metadata, zoom/full-resolution links, filters, navigation, explicit saves, notes/corrections; Asian draw/move/resize/delete/undo with normalized class-0 YOLO export; WCS overlays/category review; dashboard and complete JSON export.
- Human decisions persist separately in ignored `ml/data/review/human_review/decisions.json`; Asian saves target only existing labels_pending basenames and preserve first original label backups. Official datasets/manifests and inherited review CSVs never rewritten. Single-server/single-tab workflow documented. No interactive contact-sheet grid; individual review provided.
- Verification: `backend/.venv/bin/python -m pytest ml/tests/test_dataset_reviewer.py -q`: 8 passed. Full `backend/.venv/bin/python -m pytest -q`: 148 passed, 2 dependency warnings. `backend/.venv/bin/ruff check .`: passed. Extracted browser JavaScript passed `node --check`; `git diff --check` passed.
- HTTP smoke tests: catalogue counts correct; served Asian image bytes identical to local original; uncatalogued path returns 404; tokenless save returns 403. All eight frozen manifest checksums reverified. Temporary-data tests cover save/restart/correction, preserved source CSV/manifests, valid YOLO export and rejected invalid boxes. No human review records generated. Test server stopped.
- Limitation: canvas drag/resize usability not interactively browser-tested; first-session check remains. JSON export only. No automatic decisions/quarantine/import, Colab notebook, training, evaluation or push. Existing unrelated exporter edits remain untouched.

## Final v2 human-review import and frozen r1 — 2026-12-19

- Located 79 real saved human records: all20 pending pairs, all15 Asian images,44 WCS images. Snapshot hash `f17cbdadd00e809d979c347eb747461088040000fb51356f0c1fbc1b4a2f4f4f`; preserved in results/v2_r1/human_review_snapshot.json.
- Pair totals including10 inherited unrelated:6 duplicate /7 related /17 unrelated /0 uncertain. Excluded15 train/val images through related location groups; original datasets remain untouched. Reproducible additive builder: `python -m ml.scripts.finalize_v2_review` (refuses overwrite).
- Imported8 valid human Asian annotations/8 boxes/5 locations/5 sequences;7 unsuitable omitted. Pending original labels retained. Fixed eight-decimal serialization edge overflow by inward clipping only in revised labels; first failed build retained locally as attempt1. Manifest annotation_status corrected to required `reviewed`.
- WCS44/1254 reviewed:39 Correct,1 incorrect box (human note: zebra labelled elephant),3 ambiguous,1 unsure;1210 unreviewed. All were holdout positives, not representative. Revised holdout excludes only objective zebra annotation issue and adds8 Asian images:390 total. Four ambiguous/unsure original holdout examples retained. Partial QC explicitly accepted by user, not a training blocker.
- Frozen elephant_v2_r1: train2971 (1906 positive/1065 negative;3068 boxes), val697 (498/199;1226 boxes), test390 (107/283;141 boxes). Original383 holdout and611 historical benchmark retained. Detailed source/species/role counts, exclusions and checksums: results/v2_r1/summary.json.
- Validator0 issues. New cross-split/historical perceptual scans: no unresolved candidates beyond reviewed unrelated pairs. Asian-vs-existing-holdout scan also0 candidates. All4058 image/pixel checksums verified,4058 label checksums recorded. No cross-boundary exact/pixel/known-location/sequence intersection. All8 original manifests and74 tracked v1 artifacts unchanged; best/last match original returned archive. Scope excludes guarantees for unknown provenance or perceptual transforms outside hash thresholds.

## V2 Colab package, notebook and evaluation preparation — 2026-12-19

- Dataset freeze committed as `0238a71` (4 conflicting train/val groups;15 images excluded). Exporter generalized with explicit `--version elephant_v2 --revision r1`, CRC, manifest/image/initial-weight hash verification and preserved prior ZIP backup. Generated package excludes all tests and pending annotation data.
- Final ZIP `ml/exports/suchana_elephant_v2_training.zip`:580107411 bytes;SHA256 `c53cae4c382593088a22bb252a9718f4e04e29d11563bfcf4a2f6d9bc88af1c8`.2971 train/697 val image-label pairs;7350 archive entries;7336 image/label entries byte-identical to frozen revision. Portable YAML and both manifests verified. Original model SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1` verified. Old ZIP retained as *_before_r1.zip.
- Created32-cell v2 notebook from successful v1: independent paths, pinned ZIP and weight hashes, manifest/image checks, GPU check, persistent Drive runs, guarded new run, explicit checkpoint resume, plots and guarded result export. v1 notebook unchanged. Major hyperparameter comparison found0 differences. Ultralytics8.4.151 retained; CUDA Torch supplied by Colab and recorded (v1 actual2.14.1+cu130), replacing inherited exporter torch2.14.0 pin. No Colab/GPU execution claimed.
- Added three-model evaluator reusing existing AP/inference/threshold metrics, common r1 validation, separate historical/fresh roots, strict class mapping, fixed0.35 plus common F1-grid threshold selection, absent-subgroup nulls and non-overwriting output directory. Prepared only; no inference performed.
- Updated guide, model card and protocol. Weight academic-use licensing reference verified against https://www.ultralytics.com/license; AGPL conditions apply, not unrestricted redistribution. No license purchase or publication.
- Tests: full `backend/.venv/bin/python -m pytest -q`:151 passed,2 dependency warnings. Relevant ML suite:120 passed. `backend/.venv/bin/ruff check .`:passed.32-cell notebook JSON/code AST checks passed; v1 paths absent from code. `git diff --check`:passed. Full r1 dataset validator:0 issues. Training package CRC/content/manifests/model checks passed.
- Training preparation locally verified; partial visual review remains a disclosed limitation. Actual dependency installation/GPU training must be verified by user in Colab. No training, final holdout evaluation, application integration or push performed.

## V2 returned Colab training evidence — 2026-12-19

- Safely extracted36 archive entries after CRC/path/symlink checks; no existing artifact overwritten. Both best/last SHA256s match archived validation metadata. Training package SHA256 and train/val manifest hashes match frozen r1; actual args.yaml matches all requested hyperparameters. Initial COCO weights hash verified.
-88 completed epochs; best epoch68 by recorded mAP50–95 and checkpoint train_metrics. Best-epoch CSV: precision0.81243, recall0.74189, AP50=0.808, AP50–95=0.44988. Separate archived post-training validation: precision0.8056811661423147, recall0.747395034281878, AP50=0.8076559863281265, AP50–95=0.45064756663496874.
-CSV final elapsed time5246.39s; validation duration field null. User-reported wall time5287.07s retained explicitly as reported, not independently verified. Tesla T4, Python3.13.18, Torch2.14.1+cu130, Ultralytics8.4.151 recorded.
- Evaluation underway on unchanged611 historical and390 fresh holdouts with frozen697 common validation. Before-evaluation3408 file hashes captured; image/pixel hashes, all12 protected manifest hashes and all4058 r1 label checksums verified. No retraining or production integration.

## Completed three-model external evaluation — 2026-12-20

- Executed both benchmarks with `detector/.venv/bin/python -m ml.scripts.evaluate_three_models --benchmark historical|fresh --v2-weights ml/models/elephant_v2/weights/best.pt --out-dir ml/results/comparison_v2/{benchmark}`. Initial full-image-list runs exceeded comfortable memory (sampled peak18.7GB) and were interrupted before results; preserved logs. Switched all models to identical bounded single-image batches and completed both runs. imgsz640, NMS0.70, match IoU0.50, confidence floor0.001, max_det300; Torch2.14.0/Ultralytics8.4.151. AP remains confidence ranked, not threshold-filtered.
- Common frozen697 validation predictions and sweeps are byte-equivalent across benchmark runs. Predefined F1 grid selected COCO0.35, v1=0.50, v2=0.35; no test tuning. Historical outputs are fresh matched reruns, differ slightly from older batching/runtime results, and do not overwrite prior evidence.
- Fresh390 at0.35: COCO P/R/F1=.6241/.5887/.6058, AP50/.95=.5624/.4563, TP/FP/FN83/50/58, negative FP34/283; v1=.3185/.5603/.4062, AP=.3619/.2485,79/169/62,113/283; v2=.7143/.6028/.6538, AP=.6693/.4993,85/34/56,19/283. v1 at selected0.50: P/R/F1=.3503/.4894/.4083,69/128/72,97/283.
- Historical611 at0.35: COCO=.7643/.3261/.4571, AP=.4258/.3177,120/37/248,22/318 negative FP; v1=.4623/.3832/.4190, AP=.3299/.1946,141/164/227,101/318; v2=.7759/.4891/.6000, AP=.6033/.4154,180/52/188,15/318. v1 selected0.50: P/R/F1=.5066/.3152/.3886,116/113/252,81/318.
- Recommend v2/0.35 for next academic prototype experiment based primarily on fresh evidence, without integration. Fresh Asian4/8 vs COCO2/8; African both81/133; sequence71/99 vs61/99. V2 still misses56 boxes and has19 negative-image false alarms in this sampled set; empty FPR2/149 vs COCO0. Historical African recall is lower for v2. Small Asian sample, partial nonrepresentative WCS review and four uncertain test examples limit conclusions. Fresh holdout has now informed model selection; no claim that it remains untouched for future iterations.
- Generated comparison_v2/COMPARISON.md, overall/subgroup JSON+CSV, six full prediction JSON+CSV streams, two comparison charts and24 deterministic FP/FN overlays with index. Updated v2 model card with precise archived training values and measured metrics. 3408 protected files unchanged after evaluation;73 historical tracked artifacts unchanged; all frozen r1 labels and12 manifests verified. Full dataset validator0 issues.
- Added regression coverage for subgroup denominators/AP threshold independence and bounded inference. Relevant ML suite122 passed; Ruff and diff checks passed. Full suite initially152 passed before bounded-inference test, then152 passed/1 browser timeout; final rerun result recorded below. Existing browser test not weakened.
- Final full-suite rerun:153 passed,2 dependency deprecation warnings in16.27s; prior browser/WebSocket timeout did not recur. ML122 passed. Ruff passed. No retraining, protected dataset changes, production integration or remote push. Training evidence commit `c7e1477`; evaluation commit follows this entry.

## Phase 2 — v2 integration and timed confirmation — 2026-12-23

- Audited entry point detector/detector.py: synchronous webcam capture/inference/overlay; Preview thread renews camera permission and sends JPEG previews; NetworkWorker polls backend settings, heartbeats and delivers queued UUID events; EventGate and backend enforce cooldown. Previous implicit COCO fallback and single-frame event emission replaced. No frontend redesign or unrelated alert/security changes.
- Explicit profiles: elephant_v2 default, class0 only, SHA256 `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`; COCO explicit opt-in,80 classes with elephant20, SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`. Profile validation precedes inference; no download/fallback. Paths resolve from detector directory independent of CWD. Missing/corrupt/incompatible models fail with guidance, attempt inactive heartbeat and exit; unreachable backend retains existing expiry semantics.
- Default confidence0.35, imgsz640. New backend databases seed0.35; existing persisted settings remain authoritative and untouched. Local obsolete detector .env defaults migrated without exposing/changing credentials. Existing users should select0.35 in dashboard Settings for this experiment.
- Confirmation:3 positives among latest5 valid observations, at most2 observations/sec (0.5s cadence),5s max age. Negative observations occupy window; multiple elephants yield one vote; identical capture bytes deduplicated. Camera interruption, pause/resume and settings changes reset evidence. Events require current positive and non-stale inference result before existing cooldown/queue. Approximately1s minimum observation span at target cadence is theoretical, not measured alert latency. Repeated static bytes may conservatively delay confirmation. No video accuracy improvement claim.
- Added profile/hash loader, local verified archive-member restoration, configuration constraints and regression tests. Actual load validated v2 names {0:elephant} and SHA256. Three immutable-image smoke checks: Asian image3e16f198… one class0 detection at0.799508; African0c794068… zero; cattle0b2f346c… zero. These are smoke checks, not a new independent evaluation. Evidence: ml/results/v2_integration_smoke.json.
- Tests: detector/API focused40 passed; full171 passed with2 existing dependency warnings; ML122 passed; Ruff and diff checks passed. New tests cover strict mappings, missing/corrupt weights, bad configuration, isolated/insufficient positives, expiry/window eviction, duplicate frames/cadence, threshold reset, and actual mocked capture-loop resets on interruption/pause. Existing threshold rejection test now explicitly sets0.60; added separate0.35 default acceptance/rejection test. No existing assertion weakened.
- Preservation:3408 protected image/label/manifest hashes and143 tracked historical model/manifest/comparison artifacts unchanged (v2_integration_preservation.json). Model load works after mocked CWD change. No real webcam/video session or external notification delivery performed in this batch.
- Teacher feedback status: ML protocol/baselines/training/card/selection completed in earlier phases; explicit model integration and3-of-5 confirmation completed here. Headless GUI calls now guarded and pause resets covered. Remaining: durable offline delivery, cooldown/retry semantics beyond existing behavior, persisted settings cache, richer status/pause policy, video/RTSP sources, push/browser hardening, security/throttling/upload/JWT items and CI execution. Outside this batch; not claimed complete. Real video confirmation operating-point validation and controlled camera run remain necessary.
- No retraining, external publication, remote push or protected dataset modification. This phase explicitly authorizes switching the controlled prototype default to v2; earlier no-integration restrictions applied to prior phases.
- Implementation committed locally as `d1196f7`. Detector-specific final run:26 passed. Operator documentation and environment example committed separately in the following documentation commit.

## Phase 3 — durable event delivery and offline authority — 2026-12-28

- Audited synchronous capture/confirmation, EventGate, bounded memory queue, retry worker, preview permission renewal, backend ingestion, unique UUID/alert indexes and notification path. Actual losses: memory-only queue disappears on restart; five-attempt limit drops events;429 was permanent; preview permission expired after6s offline; settings were memory-only; duplicate UUID payloads were not compared. No model/training changes.
- Added SQLite Outbox: metadata+JPEG BLOB+evidence digest, status/attempts/retry/error/accepted time, persistent camera cooldown. Lock+BEGIN IMMEDIATE serialize acceptance; commit precedes cooldown consumption. Queue insertion/full disk/capacity failure logs not-accepted, retaining earlier accepted events. In-process monotonic cooldown; restart wall-clock policy documented. Default1000 undelivered events/256MiB logical data, SQLite page cap and temporary journal overhead documented. Delivered JPEGs cleared only after acknowledgement;1000 delivered metadata records retained; rejected rows remain visible.
- Replaced memory delivery queue with single-owner POSIX-locked worker; bounded network calls, jittered capped retry, no transient-attempt drop limit.401/403/408/429/5xx/timeouts retry; permanent4xx quarantine. Event UUID/timestamp persist across retries/restart. Graceful shutdown retains all pending work. Existing frame confirmation and model settings retained.
- Persistent validated schema1 settings cache uses fsync+atomic replace; no credentials. Enabled cache permits offline capture; disabled cache stays disabled; absent/invalid cache keeps first offline startup paused. Preview and worker share authority state. Backend remains authoritative; existing thresholds untouched. Offline cache has no timed expiry (Phase4 pause policy deferred).
- Backend uses existing Mongo unique event_id/detection_id indexes without destructive migration. New payload/evidence fingerprints reject conflicts. Concurrent duplicate handling repairs missing alert records and acknowledges without duplicate dispatch. Original timestamp string retained because Mongo datetime precision is milliseconds. Old queued detections no longer rejected solely for age; future-time/auth/current policy checks remain. Receipt-time backend cooldown429 is retryable. Supported one backend worker serializes distinct-event cooldown; distributed cooldown is not claimed.
- Persistence/notification boundaries: committed detection survives alert insertion failure and is repaired by retry. Ambiguous Mongo insert timeouts retain snapshot evidence rather than deleting a possibly referenced file. This can leave orphan backend images on genuinely failed insert. WebSocket/push dispatch still has a post-persistence crash window and is not exactly-once or durable; no unrelated Push/security redesign.
- Controlled experiment uses actual temporary SQLite+isolated MongoDB/FastAPI, mocked HTTP refusal/lost acknowledgement and mocked notifications.3 accepted/3 pending offline; restart recovery3 delivered/0 pending/0 rejected;1 duplicate acknowledgement;3 Mongo detections and3 alerts. Separate tests cover auth retry, permanent rejection, capacity/disk failure, concurrent acceptance, invalid cache, disabled/unknown offline authority, graceful shutdown and conflict rejection. No field reliability claim or external notifications.
- Existing tests updated for deliberate contract changes: duplicate replay must keep original timestamp; alert-write failure now retains durable detection/image and verifies repair instead of expecting rollback. Timestamp test exposed millisecond truncation and led to explicit original-time preservation, not relaxed assertions. Earlier failing runs are acknowledged; final results below.
- Preservation:3408 protected image/label/manifest files and143 historical tracked artifacts unchanged; v2 weight SHA256 verified. Evidence: ml/results/phase3_preservation.json. ML122 passed; detector35 passed; Ruff/diff checks passed. Full suite182 passed before final ambiguous-insert regression; final run recorded below.
- Remaining teacher issues: downstream notification outbox, distributed cooldown, offline authorization freshness policy/timed pause and richer status (Phase4), durable delivery under storage-device failure, video/RTSP, CI and unrelated security/push improvements. No retraining, frozen-data edits, external publication or push.
- Final full suite:183 passed,2 dependency warnings in17.71s, including the committed-but-lost-Mongo-ack evidence-retention regression. No failures hidden or assertions weakened. Final Ruff and Git diff checks passed.
- Implementation commit: `2f1b565` (durable outbox, cached authority, idempotent backend repair and regression evidence). Operator docs/environment examples are committed separately next.

## Phase 4 — camera control, detector availability, and video/RTSP input — 2026-12-29

- **Audit & fixes:** Decoupled capture authority from `preview.enabled_until` (`detector/preview.py` no longer overwrites `SettingsCache` with partial data); guarded OpenCV GUI calls in `_PreviewWindow` so display failures never crash detection/delivery; replaced fixed 2s retry with bounded exponential backoff (`RECONNECT_BASE_SECONDS=1.0`, `RECONNECT_MAX_SECONDS=30.0`); shortened heartbeat/offline defaults (`HEARTBEAT_SECONDS=5`, `HEARTBEAT_TIMEOUT_SECONDS=15`) and added explicit states (`starting`, `active`, `paused`, `degraded`, `error`, `offline`).
- **Timed pause & migration:** Added `backend/app/services/camera_policy.py` with `POST /api/v1/camera/pause` (default 15m, max 60m, non-empty reason required), `POST /api/v1/camera/resume`, `POST /api/v1/camera/maintenance`, `GET /api/v1/camera/audit`, and server-side expiry enforcement. Legacy `camera_enabled=False` without `pause_until`/`maintenance_lock` migrates safely to `maintenance_lock=True` without silently enabling detection.
- **Offline freshness:** Added `SETTINGS_MAX_AGE_SECONDS=1800` (30m) and conservative backward wall-clock jump (>60s) expiry in `SettingsCache.evaluate_authority`. Expired or missing caches keep detection paused; disabled caches remain disabled; offline timed pauses auto-resume only while the cache is still fresh and not maintenance-locked.
- **Sources:** Added `detector/source.py` (`OpenCVSource`) supporting `webcam` (default), `video` (source-media timestamps in `VIDEO_REALTIME=false` mode, explicit EOF without silent looping, `ALLOW_VIDEO_ALERTS=false` default), and `rtsp` (credential redaction via `redact_rtsp_url` and `sanitize_error_text`).
- **Dashboard:** Updated `web/index.html`, `web/monitor.js`, `web/app.js`, `web/style.css` with timed-pause inputs, prominent pause/maintenance banner, truthful `detector_state`, and local-queue vs remote-delivery distinction.
- **Preservation & verification:** `elephant_v2` weights (`f9552c11...`), COCO baseline mode, frozen datasets, and ML evaluation artifacts remain untouched.

## Phase 5 — Web Push reliability, application security, and CI — 2026-12-29

- **Durable notification outbox (`backend/app/services/notifications.py`):** Replaced fire-and-forget serial `notify()` with MongoDB `db.notification_jobs` (`unique(event_id, subscription_id)`), atomic `claim_next_job` with 30s claim expiry, crash-window repair in `create_detection` / `acknowledge`, bounded concurrent dispatch (`PUSH_MAX_CONCURRENCY=5`), jittered backoff with `Retry-After`, 900s TTL expiry, and 60s delayed-alert metadata (`delayed=true`). `404`/`410` deletes stale subscriptions; `401`/`403` preserves subscriptions.
- **Push SSRF, cap & Edge compatibility (`backend/app/routes/push.py`, `web/push.js`, `web/sw.js`):** Added `urlBase64ToUint8Array` conversion and explicit error messages in `web/push.js`; allowed regional `*.notify.windows.com` Edge WNS hosts while rejecting HTTP, embedded credentials, custom ports, fragments, and IP literals; enforced `MAX_SUBSCRIPTIONS_PER_USER=5` with cross-account hijack protection (`409`). Real Microsoft Edge was not available on this macOS host; Chromium was tested via Playwright.
- **Security & CI (`rate_limit.py`, `upload_guard.py`, `config.py`, `.github/workflows/ci.yml`):** Added single-worker bounded `SlidingWindowLimiter` (`5/60s` login IP + normalized email, ignoring spoofed `X-Forwarded-For` unless `TRUSTED_PROXY_IPS` matches; `30/60s` writes; `60/60s` detections); added ASGI `UploadGuardMiddleware` enforcing `X-Detector-Key` (`401`) and `Content-Length`/streaming size bounds (`413`) before multipart buffering; lowered default `ACCESS_TOKEN_EXPIRE_MINUTES` to `60`; added `.github/workflows/ci.yml` (Ruff, `node --check`, detector/ML unit tests without local `.pt` weights).
- **Preservation:** `elephant_v2` weights (`f9552c11...`), COCO baseline, frozen datasets, and Phase 1–4 features remain intact.

## Phase 6A — final engineering audit and video evaluation infrastructure — 2026-12-29

- **Final engineering audit & fixes:** Created `docs/TRACEABILITY.md` mapping all 26 teacher feedback items. Closed Phase 5 verification gaps: added autonomous `reconcile_missing_jobs` in `backend/app/services/notifications.py` (with `notification_enqueued` tracking on `db.alerts` and `_drain_lock`), enforced `requests.Session.max_redirects = 0` on outbound `webpush` calls, updated `backend/tests/conftest.py` (`SUCHANA_TEST_MONGO_URI`) and `.github/workflows/ci.yml` to include MongoDB 7 + backend integration + Playwright Chromium browser tests, and added `ml/scripts/verify_preservation.py` for SHA256 checksum verification of protected weights and manifests.
- **Video evaluation infrastructure:** Added `ml/VIDEO_EVALUATION_PROTOCOL.md`, `ml/data/video/{raw,annotations,manifests,review}/` templates, `ml/tools/video_annotator.py`, `ml/scripts/evaluate_video.py` (reusing `OpenCVSource`, `ConfirmationWindow`, `EventGate`, `load_model` in offline media-time and real-time modes), `ml/results/video_evaluation/experiment_configs.json`, optional `metrics_callback` instrumentation in `detector/detector.py`, `ml/tests/test_video_evaluation.py`, and `docs/MANUAL_VALIDATION_GUIDE.md`.
- **No video downloads or Phase 6B evaluation executed yet;** no model retraining or remote push performed.

## Phase 6B — video dataset preparation — 2026-12-29

- **Video inventory & manifest (`ml/scripts/prepare_video_manifest.py`):** Inspected all 8 local videos in `ml/data/video/raw/` (`158.343s` total, all 8 decoded cleanly with reliable advancing timestamps, 0 exact/near duplicates, 7 clips under 30s). Generated `ml/data/video/manifests/video_manifest.csv` and `ml/results/video_evaluation/video_inventory_report.json` with all unknown provenance/labels marked `pending_review`.
- **Annotation workflow (`ml/tools/video_annotator.py`):** Added `--manifest` resume mode, remaining-task counter, `-/+0.5s` and `-/+2s` seek, `U` undo, `N` reviewed-negative confirmation, and `X` next-video progression.
- **Protocol audit & preservation (`ml/VIDEO_EVALUATION_PROTOCOL.md`, `ml/scripts/evaluate_video.py`, `ml/scripts/verify_preservation.py`):** Documented 5.0s post-event tolerance justification, added predefined `strict_within_event_sensitivity` (`0.0s`), and expanded `verify_preservation.py` to verify all `4,058` `v2_r1` images and `4,058` labels (`failures: []`). No final evaluation executed yet.
- **Automated visual review & exploratory freeze (`ml/scripts/finalize_video_dataset.py`):** Extracted timestamped contact sheets (`0.5s`/`1.0s`) and recovered `kMDItemWhereFroms` provenance from macOS xattrs (`7` Pexels videos under Pexels License; `asian_night_001` excluded for unresolved `app.ytsave.to` licence and compiled time-lapse scene cuts). Visually inspected all 8 contact sheets independently of YOLO models; populated AI-assisted annotations (`3` elephant events, `1` ignored black-tail interval `[18.6, 21.288]` in `african_day_001`) and froze `video_manifest_frozen.csv` + `event_annotations_frozen.csv` (`138.743s` eligible, `101.142s` negative exposure).

## Phase 6C — final continuous-video system evaluation — 2026-12-29

- **Pre-evaluation verification:** Verified SHA256 checksums of `video_manifest_frozen.csv` (`9a11193c...`), `event_annotations_frozen.csv` (`2a5a435d...`), `VIDEO_EVALUATION_PROTOCOL.md` (`9c1b0861...`), `experiment_configs.json` (`cd7e6781...`), and all 3 model weights (`yolo11n.pt` `0ebbc80d...`, `elephant_v1` `3aa6e702...`, `elephant_v2` `f9552c11...`).
- **Offline media-time experiments (`E1`–`E5`):** All 5 matched `3/3` GT events (`recall=1.0`, 95% CI `[0.4385, 1.0]`). `E1` (COCO `0.35`, `3/5`) had `1` FA (`wildlife_001`, `FA/hr=35.59`, `precision=0.75`, `F1=0.8571`). `E2`/`E3` (v1) had `3` FA (`buffalo_001`, `cattle_001`, `wildlife_001`). `E4`/`E5` (v2) had `0` FA on `cattle_001` but `3` FA (`buffalo_001`, `empty_001`, `wildlife_001`, `FA/hr=106.78`, `precision=0.50`, `F1=0.6667`). `E4` (`3/5`) vs `E5` (`1/1`) ablation yielded identical counts (`1.014s` vs `0.0s` mean latency). Strict `0.0s` matching matched `5.0s` across all runs.
- **Real-time & E2E experiments:** Real-time paced `elephant_v2` on macOS arm64 MPS processed `3,873` frames (`138.743s` in `139.019s` wall, `27.86` FPS, median inference `22.224 ms`). Isolated E2E on `asian_day_002.mp4` persisted `1` detection, `1` alert, `1` notification job, and `1` mocked Push completion (`8.0 ms` job-to-push).
- **Artifacts:** Generated `ml/results/video_evaluation/VIDEO_EVALUATION_REPORT.md`, comparison/ablation/subgroup CSVs, `realtime_performance.json`, `e2e_experiment_summary.json`, and 6 charts under `ml/results/video_evaluation/charts/`.

## Phase 7 — final academic evidence and documentation preparation — 2026-12-29

- **Statistical reporting correction (`ml/scripts/report_video_evaluation.py`):** Replaced `scipy` fallback (Wilson / normal approximation) with pure-Python exact Clopper-Pearson (`[0.2924, 1.0]` for `3/3`), Wilson (`[0.4385, 1.0]`), and exact two-sided Poisson exposure-based intervals (`[0.9011, 198.3144]` for 1 FA and `[22.0207, 312.0581]` for 3 FA in `101.142s`) without altering observed counts or point estimates. Added unit test `test_statistical_confidence_intervals` in `ml/tests/test_video_evaluation.py`.
- **Academic evidence directory (`docs/final_report_evidence/`):** Created `00_PROJECT_OVERVIEW.md` through `17_FINAL_RESULTS_SUMMARY.md`, 12 Mermaid `.mmd` diagrams in `diagrams/`, permitted figures/tables in `figures/` and `tables/`, and consolidated `SUCHANA_FINAL_EVIDENCE.md`.
- **Portable evidence package:** Built `ml/exports/suchana_final_academic_evidence.zip` (`425,467` bytes, SHA256 `4e4ac20c958e894e50b5e8dca6e2865cdc3df5fa18e65c392b01073e9d78cb56`, `58` entries, CRC verified), excluding raw datasets, raw videos, restricted frames, weights, venvs, runtime DBs, and secrets.

## Phase 8A–8B — GitHub publication and submission verification — 2026-12-29

- **Publication safety & browser test fix:** Ignored local-only contact sheets/probes in `.gitignore` (`1cf2781`) and fixed the intermittent `5.25s` `alert.mp3` `ended` race in `scripts/check.cjs` (`566035d`). Updated `README.md` (`ccf60f8`) and `.github/workflows/ci.yml` (`4805c30`, `3322491`).
- **GitHub push & hosted CI:** Pushed `master` to `origin`; GitHub Actions `CI` (`lint-and-test`, run `52480980677`) passed (`success`) on `3322491`.
- **Release & verification:** Created annotated tag `v1.0.0-prototype` on `3322491` and published GitHub Release `Suchana v1.0.0-prototype — MCA Final Submission` with `suchana_elephant_v2_release.zip` (`2d219c3c...`) and `suchana_final_academic_evidence.zip` (`4e4ac20c...`). Downloaded `suchana_elephant_v2_release.zip` into an isolated temp dir, restored via `detector.restore_model`, and verified `best.pt` SHA256 (`f9552c11...`) and `{0: 'elephant'}` class mapping. Recorded submission details in `docs/FINAL_SUBMISSION.md` and `docs/TEACHER_ISSUE_RESPONSE_DRAFT.md`.
