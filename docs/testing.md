# Verification and demonstration

Results are recorded in [PROGRESS.md](../PROGRESS.md). Do not treat synthetic events, mock API responses or a blank-frame inference check as elephant accuracy measurements.

## Automated Python checks

```sh
backend/.venv/bin/pytest -q
backend/.venv/bin/ruff check backend detector scripts ml/scripts
```

The backend tests start a temporary `mongod` on a dynamically selected loopback port. Each test uses a random `suchana_test_...` database with a temporary upload directory and its own generated fixture account. They never use production MongoDB, real account credentials or the default `suchana` database. Missing `mongod` causes explicit skips. MongoDB startup failure causes a test failure with the temporary log location.

Coverage includes login success/failure, protected routes, current user, detector API key, real image upload/retrieval, listing/details/delete, alert creation/acknowledgement, dashboard, settings, malformed images/IDs/timestamps, threshold, server cooldown, UUID retry deduplication, online/offline heartbeat and authenticated WebSocket delivery. Detector tests cover elephant name mapping, below threshold, valid events, cooldown suppression/expiry, request failures and invalid settings without a camera/model.

## Browser workflow

With Chrome and Node installed, run from the repository root. The optional browser check uses loopback port 18191 and the isolated MongoDB fixture. Without Playwright it skips.

```sh
npm install --prefix .tools/webtest playwright
backend/.venv/bin/pytest backend/tests/test_web.py -q
```

Chrome signs in at phone width, receives a synthetic alert, loads the protected image, opens details, acknowledges, checks history, saves settings, reloads and signs out.

## Manual live elephant demonstration — pending

1. Start the real MongoDB/backend, create an admin and sign in on the browser.
2. Start `detector/.venv/bin/python -m detector.detector` at the repository root. Check webcam preview, model name and online/monitoring status.
3. Use a lawful elephant image/video in a controlled demonstration (or an authorized, safe recorded source). A photo displayed to a webcam is a demonstration, not field validation. Do not approach wildlife for this test.
4. Confirm elephant-only boxes and confidence; below-threshold frames must not create events.
5. Confirm one image/record/alert reaches the app, with matching confidence/time and readable image.
6. Keep the elephant visible: inference/boxes continue, but no additional event until cooldown expires. Confirm a later event can occur after expiry.
7. Acknowledge the alert. Verify unread counts and details change.
8. Change threshold/cooldown in the browser; wait up to the configured settings poll interval and verify detector behavior changes.
9. Disconnect Wi-Fi or stop the backend temporarily. Observe useful UI error/reconnect state. Reconnect and confirm stored history returns.
10. Stop the detector with Q/Ctrl+C; confirm monitoring inactive on graceful shutdown or offline after heartbeat timeout. Confirm the camera is released.

Record date, device, model file/version, settings, sample provenance, outcomes and failures. Use held-out labeled data for precision/recall/mAP; the above workflow checks are not a substitute for evaluation.
