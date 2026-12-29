# 12 — Software Testing

- **Test Suite Progression:**
  - Phase 0 baseline: `31 passed`
  - Phase 2–3 data/manifest/curation: `87` -> `134` -> `153 passed`
  - Phase 2–3 detector reliability & `v2` integration: `171` -> `183 passed`
  - Phase 4 camera lifecycle, timed pause, freshness & video/RTSP: `196 passed`
  - Phase 5–6A durable notifications, SSRF, rate limit, ASGI upload guard & video harness: `204` -> `208 passed`
  - Phase 6B–7 final suite (with exact CI tests): **`211 passed`**, `0 failed`, `0 skipped` (`backend/.venv/bin/python -m pytest -q`).
- **Suites Covered:** `backend/tests/` (API, failures, delivery reliability, Web Push, Phase 4 policy, Phase 5 security, Playwright Chrome `test_browser`), `detector/tests/` (logic, API client, `v2` integration, reliability, Phase 4 lifecycle), `ml/tests/` (manifest, dataset validation, curation, inspection, train script, reviewer, `v2` prep/posttraining, video evaluation & CIs).
- **Static & Preservation Checks:** `ruff check .` (`All checks passed!`), `node --check` on all 5 JS files (`web/app.js`, `monitor.js`, `api.js`, `push.js`, `sw.js`), `git diff --check`, and `ml/scripts/verify_preservation.py` (`2` weights, `12` manifests, `6` artifacts, `4,058` labels, `4,058` images, `0` failures).
