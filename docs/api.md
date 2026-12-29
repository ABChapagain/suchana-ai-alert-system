# API contract

Server origin example: `http://127.0.0.1:8000`; REST prefix `/api/v1`. Interactive request schemas: `/docs`; OpenAPI JSON: `/openapi.json`. All JSON timestamps include UTC timezone information. IDs are strings.

**Admin authentication:** `Authorization: Bearer <JWT>`. **Detector authentication:** `X-Detector-Key: <key>`. No auth is needed for login/health. No public registration.

| Method / path | Authentication | Request | Successful response |
|---|---|---|---|
| GET `/health` | none | none | 200 `{status: ok, database: connected}` |
| POST `/api/v1/auth/login` | none | JSON email, password | 200 access_token, token_type=bearer |
| GET `/api/v1/auth/me` | admin | none | 200 id, name, email, role, created_at, updated_at |
| POST `/api/v1/detector/detections` | detector | multipart fields below | 201 detection; 200 existing detection on UUID retry |
| GET `/api/v1/detections` | admin | page=1, page_size=20 | 200 paginated detections, newest detected_at first |
| GET `/api/v1/detections/{id}` | admin | ObjectId | 200 detection plus alert object/null |
| DELETE `/api/v1/detections/{id}` | admin | ObjectId | 204; deletes alert and image too |
| GET `/api/v1/media/{filename}` | admin | generated 32-hex `.jpg` filename | 200 JPEG bytes, private/no-store |
| GET `/api/v1/alerts` | admin | page, page_size; optional status=unread/acknowledged | 200 paginated alerts with nested detection |
| GET `/api/v1/alerts/unread` | admin | page, page_size | 200 unread alerts, newest first |
| PATCH `/api/v1/alerts/{id}/acknowledge` | admin | no body | 200 acknowledged alert, original acknowledgement preserved on repeat |
| GET `/api/v1/dashboard/summary` | admin | none | 200 counts/latest/status object below |
| GET `/api/v1/settings` | admin | none | 200 settings singleton |
| PATCH `/api/v1/settings` | admin | both confidence_threshold and alert_cooldown_seconds | 200 updated settings |
| GET `/api/v1/detector/settings` | detector | none | 200 settings; no JWT needed by detector |
| GET `/api/v1/system/status` | admin | none | 200 detector_online, monitoring_active, last_heartbeat, model_name, camera_source |
| POST `/api/v1/detector/heartbeat` | detector | monitoring_active bool, model_name string, optional camera_source | 200 `{ok: true}` |
| WS `/ws/alerts` | first-frame JWT | authenticate message below | connected/event/pong messages |

## Detection upload

`multipart/form-data` fields:

```text
event_id       required UUID (reuse for retries of this same event)
confidence     required finite float, 0–1 and at least current backend threshold
detected_at    required timezone-aware ISO 8601 timestamp
camera_source required nonempty string, max 100 characters
model_name    required nonempty string, max 120 characters
image          required JPEG/PNG file, default max 5 MiB, at most 16 megapixels
```

The server fixes detected_class to elephant. A timestamp older than 24 hours or more than two minutes into the future is rejected. Upload content is decoded and normalized; a declared MIME type alone does not establish validity. Cooldown is server-enforced per camera source and returns 429 with Retry-After. The authenticated detector is trusted to run actual inference; the server does not independently classify the uploaded image.

Illustrative response values (not a real detection or accuracy result):

```json
{
  "id": "507f1f77bcf86cd799439011",
  "detected_class": "elephant",
  "confidence": 0.87,
  "detected_at": "2026-09-14T10:00:00Z",
  "image_url": "/api/v1/media/0123456789abcdef0123456789abcdef.jpg",
  "camera_source": "laptop-webcam-0",
  "model_name": "yolo11n.pt (pretrained COCO)",
  "alert_generated": true,
  "created_at": "2026-09-14T10:00:01Z"
}
```

Pagination envelope: `{items: [...], page: 1, page_size: 20, total: 42}`. `page >= 1`, `1 <= page_size <= 100`. Alert objects include id, detection_id, message, status, created_at, acknowledged_at/by and a nested detection on list endpoints.

Dashboard: total_detections, detections_today, total_alerts, unread_alerts, latest_detection (nullable), today_timezone=`UTC`, detector_online, monitoring_active, last_heartbeat, model_name, camera_source.

Settings PATCH example: `{"confidence_threshold":0.60,"alert_cooldown_seconds":30}`. Both fields are required; threshold 0.10–0.99, cooldown integer 1–3600. GET additionally returns id, updated_at and updated_by. Heartbeat example: `{"monitoring_active":true,"model_name":"yolo11n.pt (pretrained COCO)","camera_source":"laptop-webcam-0"}`.

## WebSocket

Connect to `/ws/alerts`, then within 10 seconds send:

```json
{"type":"authenticate","token":"YOUR_ACCESS_TOKEN"}
```

The server responds `{"type":"connected"}`. Send `{"type":"ping"}` for a `pong`. A new stored event produces:

```json
{"type":"elephant_alert","data":{"alert_id":"...","detection_id":"...","message":"Warning: Elephant detected!","confidence":0.87,"detected_at":"2026-09-14T10:00:00Z","image_url":"/api/v1/media/0123456789abcdef0123456789abcdef.jpg"}}
```

`data_changed` follows acknowledgement/deletion; `settings_changed` follows settings changes. Consumers refresh REST data. Invalid/missing/expired authentication closes with 4401; database unavailability during authentication uses 1013. JWTs are not put into URLs. Sockets do not replay history—reconnect clients fetch REST lists/unread state.

## Errors

```json
{"error":{"code":422,"message":"Request validation failed","details":[{"field":"body.confidence_threshold","message":"Input should be greater than or equal to 0.1"}]}}
```

`details` appears for request validation only. No input passwords/secrets are echoed. Common codes: 401 unauthorized/invalid login/key/token; 404 missing detection/alert/image; 409 duplicate record; 413 image too large; 415 invalid/unsupported image; 422 invalid ID/body/settings/threshold/time; 429 cooldown; 503 database or file storage unavailable; 500 unexpected server failure. Login does not reveal whether an email exists. Health may return 503 if MongoDB becomes unavailable after startup.

## Live preview

GET /api/v1/camera/frame requires an admin JWT. Returns a no-store JPEG or 204 when no fresh frame exists. Each request renews viewer demand for four seconds. POST /api/v1/detector/preview requires X-Detector-Key. An empty request checks demand. Send raw JPEG bytes up to 512000 bytes while active. Response includes an active boolean. Preview shares one worker's memory and expires for display after two seconds.

PATCH /api/v1/camera requires an admin JWT and a JSON boolean such as `{"enabled":false}`. The response, system status, dashboard summary and detector preview response include camera_enabled (requested state). Check detector_online and monitoring_active for confirmed operation. Disabled cameras return no preview and reject new events with 409.

Detection uploads accept an optional elephants JSON array in a multipart text field. Each entry has confidence and integer x, y, width and height in capture pixels. Array order matches numbered boxes. The API derives elephant_count and peak confidence for storage and live alerts. Missing measurements indicate an unknown count.

Admin Web Push routes under /api/v1/push include GET /key (public VAPID key), PUT /subscription (browser subscription JSON, returns id) and DELETE /subscription/{id} (own device only). Each new detection schedules encrypted notification delivery. Expired endpoints are removed on 404/410.

## Timed pause, maintenance lock, and audit (Phase 4)

- `POST /api/v1/camera/pause`: admin JWT; JSON `{"duration_minutes": 15, "reason": "..."}` (`1..MAX_PAUSE_MINUTES`, default 15, max 60; non-empty `reason` required). Rejects with `409` if `maintenance_lock` is active.
- `POST /api/v1/camera/resume`: admin JWT; optional JSON `{"reason": "...", "unlock_maintenance": false}`. Clears active timed pause (or unlocks maintenance when `unlock_maintenance: true`).
- `POST /api/v1/camera/maintenance`: admin JWT; JSON `{"locked": true, "reason": "..."}`. Sets or clears an explicit maintenance lock that is never overridden by timed-pause expiry.
- `PATCH /api/v1/camera`: retained for compatibility; `{"enabled": false, "reason": "...", "duration_minutes": 15}` requires a non-empty `reason`, and `{"enabled": true}` resumes normal pause.
- `GET /api/v1/camera/audit`: admin JWT; returns recent `camera_audit` records (`pause`, `extend_pause`, `resume`, `auto_resume`, `maintenance_lock`, `unlock_maintenance`, `migrate_legacy_disabled`).
- `GET /api/v1/system/status` & `GET /api/v1/dashboard/summary`: include `detector_state` (`active`, `paused`, `degraded`, `error`, `starting`, `offline`), `heartbeat_timeout_seconds` (15s default), `settings_source`, `pending_events`, `rejected_events`, `oldest_pending_age_seconds`, `last_error`, and active pause/maintenance metadata.

## Web Push, security, and rate limits (Phase 5)

- **Durable notification outbox (`db.notification_jobs`):** Every accepted detection persists one idempotent job per active admin subscription (`unique(event_id, subscription_id)`). `NotificationWorker` claims jobs atomically (`PUSH_CLAIM_SECONDS=30`) and dispatches with bounded concurrency (`PUSH_MAX_CONCURRENCY=5`), jittered retry backoff, `Retry-After` respect, `NOTIFICATION_TTL_SECONDS=900` expiry, and `PUSH_DELAYED_THRESHOLD_SECONDS=60` delayed-alert flagging. HTTP `404`/`410` removes stale subscriptions; `401`/`403` preserves subscriptions and retries. Web Push delivery is at-least-once to the Push provider (not exactly-once human delivery); WebSocket alerts remain best-effort with REST reconciliation on reconnect.
- **Subscription limits & SSRF:** `PUT /api/v1/push/subscription` enforces `MAX_SUBSCRIPTIONS_PER_USER=5`, prevents cross-account endpoint hijacking (`409`), and allows only HTTPS endpoints without credentials/ports/IP-literals on `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `push.services.mozilla.com`, `web.push.apple.com`, and `*.notify.windows.com`.
- **Rate limits & upload bounds:** `POST /api/v1/auth/login` limits failed attempts (`5/60s` per IP and normalized email, ignoring `X-Forwarded-For` unless `TRUSTED_PROXY_IPS` matches), returning `429` with `Retry-After`. `UploadGuardMiddleware` rejects unauthenticated (`401`) and oversized (`413`, `MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD_BYTES` = 5 MiB + 256 KiB) detector uploads before multipart parsing. Default JWT lifetime is `ACCESS_TOKEN_EXPIRE_MINUTES=60`.
