# MongoDB documents

Database name is configurable through `MONGODB_DATABASE`. ObjectIds serialize as strings in API responses; `_id` becomes `id`. Password hashes and internal event UUIDs are not returned. All date fields are stored in UTC; absent acknowledgement/status dates are null.

| Collection | Fields | Indexes |
|---|---|---|
| users | `_id`, name, email (lowercase), password_hash, role=admin, created_at, updated_at | unique email |
| detections | `_id`, event_id (UUID), detected_class=elephant, confidence, detected_at, image_url, camera_source, model_name, alert_generated, created_at | unique event_id; detected_at descending; camera_source + created_at descending |
| alerts | `_id`, detection_id (ObjectId), message, status, created_at, acknowledged_at, acknowledged_by (ObjectId/null) | unique detection_id; created_at descending; status + created_at |
| settings | `_id`=global, confidence_threshold, alert_cooldown_seconds, updated_at, updated_by | primary key singleton |
| system | `_id`=detector, camera_source, model_name, monitoring_active, last_heartbeat | primary key singleton |

At startup the application pings MongoDB, ensures indexes, and inserts settings only when absent. Settings updates therefore survive restarts. Alerts link to detections; one detection has one alert. Alert lists include the related detection in a batched lookup, avoiding a separate image/detail request for each row's metadata.

Delete removes related alerts, detection and local image. Acknowledgement is conditional on unread status and idempotent: a repeated acknowledgement preserves the original user/time. A repeated detection upload with the same event UUID returns the stored detection without another alert/broadcast. Cooldown uses the server's record creation time, so clients cannot bypass it by backdating an event.

There are no MongoDB transactions in this standalone-compatible prototype. A failure between operations can leave partial state despite best-effort cleanup. Do not describe these multi-collection/file operations as atomic. Preserve both the database and upload directory in backups.
