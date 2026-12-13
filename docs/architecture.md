# Architecture and decisions

The laptop owns webcam capture and YOLO inference. The browser is an authenticated monitoring client, keeping model execution, camera access and Python dependencies out of The browser.

## Event lifecycle

1. OpenCV captures a frame; YOLO returns elephant boxes and confidence scores using model class names.
2. The maximum elephant confidence must meet the current threshold. A monotonic clock enforces cooldown independently of clock corrections.
3. The detector creates an event UUID, encodes the annotated frame, and queues an authenticated multipart upload. One in-flight event plus one queue slot bounds memory.
4. FastAPI validates API key, timestamp, score, image bytes and server-side cooldown. Existing UUIDs return the existing detection to make uncertain network retries safe.
5. The backend normalizes JPEG/PNG into a uniquely named JPEG, writes the detection and associated unread alert, then broadcasts `elephant_alert`.
6. The browser receives the warning, displays an in-app message and refreshes dashboard, alerts/history and details from REST.
7. Acknowledgement records the current admin and UTC timestamp. Other connected apps refresh after `data_changed`.

## Authentication and storage

No public registration. An interactive CLI creates the admin. Argon2 hashes passwords; HS256 JWT validation checks signature, issuer, audience, expiry, issued-at and subject. Configured secrets must be random and sufficiently long. User routes require an existing admin; detector endpoints require `X-Detector-Key`.

WebSocket authentication uses a first message with a ten-second deadline, keeping JWTs out of query/access logs. The server closes sockets when tokens expire. Images require JWT authentication at `/api/v1/media/{safe_filename}`; only generated hex JPEG filenames match. Pillow verifies actual image contents, bounds pixel count, removes metadata through re-encoding, and rejects unsupported or oversized uploads. Original filenames are never trusted.

MongoDB records UTC BSON datetimes; the async client decodes aware datetimes. The browser formats timestamps locally. Daily summary boundaries are UTC and are labeled in the UI.

## Status and failures

A single system document is updated by each heartbeat, preventing unbounded heartbeat records. Online means a heartbeat is younger than 45 seconds; monitoring requires both online and an active flag. Detector settings refresh every 15 seconds. Unreachable settings keep last-known values. Network work occurs on a separate thread, so preview/inference can continue.

Application HTTP errors have a structured envelope and validation responses omit submitted input values. MongoDB startup failure stops the backend instead of presenting a misleading healthy service. Runtime outages return 503. The browser catches login/settings/network/parsing/image failures and presents retry controls. A socket reconnect refreshes REST state; missed events remain available in alerts/history without pretending the socket was durable.

## Deliberate prototype boundaries

- One backend worker and one laptop detector. In-process locks and socket clients are not shared across workers.
- Standalone MongoDB is supported using compensating cleanup if alert/detection persistence fails. No atomic transaction spans MongoDB and filesystem writes. Abrupt process failure can leave orphan records/images; backup/reconciliation is needed for deployment.
- REST pagination uses page/page_size with a maximum of 100. New inserts can shift page boundaries; UUID/ObjectId identity remains stable.
- No background push, durable detector spool, multi-camera management, password reset UI, token refresh, login rate limiter or production TLS termination is included.
- Model confidence is not calibrated field accuracy. Cooldown reduces repeated notifications but does not count unique elephants.

These choices keep the MCA implementation explainable. For deployment, evaluate failure rates, operational response protocols, privacy, power/network resilience and suitable sensors before making any safety claim.
