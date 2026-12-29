# Suchana Final Submission Record (Phase 8B)

- **Publication Date:** 2026-12-29 (Asia/Kathmandu)
- **Repository URL:** https://github.com/ABChapagain/suchana-ai-alert-system
- **Published Branch:** `master`
- **Release Tag:** `v1.0.0-prototype` (annotated: `"Suchana MCA prototype final submission"`)
- **Release Source Commit:** `3322491` (`fix(ci): exclude local-image test_catalog_and_preserved_decisions in hosted CI`)
- **Release URL:** https://github.com/ABChapagain/suchana-ai-alert-system/releases/tag/v1.0.0-prototype
- **Verified CI Workflow Run (Tag Source Commit `3322491`):** https://github.com/ABChapagain/suchana-ai-alert-system/actions/runs/52480980677 (`CI` / `lint-and-test`, conclusion: `success`)

## Published Release Assets
1. `suchana_elephant_v2_release.zip`
   - Size: `4,913,333` bytes
   - SHA256: `2d219c3cb3f861ead612e6c7b881f8bb1d779e14f7d80af8a36aa639bef6a9ce`
   - Download URL: https://github.com/ABChapagain/suchana-ai-alert-system/releases/download/v1.0.0-prototype/suchana_elephant_v2_release.zip
   - Contains: `weights/best.pt` (SHA256 `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`, `5,454,874` bytes), `MODEL_CARD.md`, `CHECKSUMS.txt`, `LICENSE_NOTICE.txt` (`AGPL-3.0`), `RESTORE.md`.
2. `suchana_final_academic_evidence.zip`
   - Size: `425,467` bytes
   - SHA256: `4e4ac20c958e894e50b5e8dca6e2865cdc3df5fa18e65c392b01073e9d78cb56`
   - Download URL: https://github.com/ABChapagain/suchana-ai-alert-system/releases/download/v1.0.0-prototype/suchana_final_academic_evidence.zip

## Model Restoration Instructions (Tested on Downloaded Asset)
```sh
detector/.venv/bin/python -m detector.restore_model path/to/suchana_elephant_v2_release.zip
shasum -a 256 ml/models/elephant_v2/weights/best.pt
```

## Verification & Teacher-Feedback Status
- **Local Test Suite:** `212 passed` (`backend/.venv/bin/python -m pytest -q`), `ruff check .` passed, JS syntax checks passed, `verify_preservation.py` passed (`4,058` labels, `4,058` images, `2` weights, `12` manifests, `6` artifacts, `0` failures).
- **Teacher Feedback (`docs/TRACEABILITY.md`):** `23` Verified, `3` Implemented but Partially Verified (`#9` multi-frame confirmation effectiveness on longer field video, `#16` physical webcam & live RTSP hardware, `#17` real Microsoft Edge Web Push).
- **Known Intermittent Test Note:** `backend/tests/test_web.py::test_browser` previously exhibited an intermittent 6s `audio.ended` race on `alert.mp3` (`5.25s`), resolved in `566035d` (`scripts/check.cjs`) and verified with consecutive passing runs locally and in hosted CI.
- **Remaining Limitations:** Academic prototype only; no Nepal field-monitoring footage, no eligible low-light/IR continuous video, small exploratory video set (`138.743s` total, `ai_assisted_unverified` annotations), `3` false alarms for `elephant_v2` vs `1` for COCO on that exploratory set, and single-worker backend deployment.
