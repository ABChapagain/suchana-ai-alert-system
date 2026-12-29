import hashlib
import json
import logging
from datetime import UTC, timedelta

from app.services.camera_policy import resolve_camera_policy
from app.services.images import save_image
from app.services.notifications import enqueue_notification_jobs
from app.utils.documents import public, utcnow
from bson import ObjectId
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

logger = logging.getLogger(__name__)


async def create_detection(app, body, event_id, image):
    db = app.state.db
    raw = image  # Already validated and normalized bytes from the route.
    canonical = body.model_dump(mode='json')
    canonical['detected_at'] = body.detected_at.astimezone(UTC).isoformat()
    fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode() + raw).hexdigest()

    async def acknowledge(existing):
        if existing.get('payload_sha256') and existing['payload_sha256'] != fingerprint:
            raise HTTPException(409, 'Event UUID reused with conflicting payload')
        if not existing.get('payload_sha256'):
            for key, value in body.model_dump().items():
                if key == 'detected_at':
                    value = value.replace(microsecond=(value.microsecond // 1000) * 1000)
                if existing.get(key) != value:
                    raise HTTPException(409, 'Legacy event UUID conflicts with stored data')
        # Repair the persistence crash window without replaying downstream WebSocket broadcasts.
        try:
            await db.alerts.update_one({'detection_id': existing['_id']}, {'$setOnInsert': {
            '_id': ObjectId(), 'detection_id': existing['_id'], 'message': 'Warning: Elephant detected!',
            'status': 'unread', 'created_at': existing['created_at'],
            'acknowledged_at': None, 'acknowledged_by': None}}, upsert=True)
        except DuplicateKeyError:
            pass  # Concurrent idempotent repair already inserted the unique alert.
        repaired_alert = await db.alerts.find_one({'detection_id': existing['_id']})
        if repaired_alert is not None:
            worker = getattr(app.state, 'notification_worker', None)
            await enqueue_notification_jobs(
                db,
                app.state.config,
                existing,
                repaired_alert,
                notify_event=getattr(worker, 'wake', None),
            )
        return public(existing), False
    # One worker serializes create/delete operations. The unique event ID also makes retries safe.
    async with app.state.event_lock:
        existing = await db.detections.find_one({"event_id": str(event_id)})
        if existing:
            return await acknowledge(existing)
        settings = await resolve_camera_policy(db, app_state=app.state)
        now = utcnow()
        if body.detected_at > now + timedelta(minutes=2):
            raise HTTPException(
                422, "Detection timestamp must not be in the future (2 minute clock tolerance)"
            )
        if not settings.get("camera_enabled", True):
            raise HTTPException(409, "Camera paused or disabled")
        if body.confidence < settings["confidence_threshold"]:
            raise HTTPException(422, "Detection confidence is below the current threshold")
        if body.elephants and any(
            b.confidence < settings["confidence_threshold"] for b in body.elephants
        ):
            raise HTTPException(422, "Elephant below current threshold")
        recent = await db.detections.find_one(
            {
                "camera_source": body.camera_source,
                "created_at": {"$gt": now - timedelta(seconds=settings["alert_cooldown_seconds"])},
            }
        )
        if recent:
            if recent.get("event_id") == str(event_id):
                return await acknowledge(recent)
            raise HTTPException(
                429,
                "Alert cooldown active",
                headers={"Retry-After": str(settings["alert_cooldown_seconds"])},
            )
        filename = await save_image(image, app.state.config.upload_dir)
        detection = {
            "_id": ObjectId(),
            **body.model_dump(),
            "elephant_count": len(body.elephants) if body.elephants else None,
            "event_id": str(event_id),
            "payload_sha256": fingerprint,
            "detected_at": body.detected_at.astimezone(UTC),
            "detected_at_original": body.detected_at.isoformat(),
            "image_url": f"/api/v1/media/{filename}",
            "alert_generated": True,
            "created_at": now,
        }
        alert = {
            "_id": ObjectId(),
            "detection_id": detection["_id"],
            "message": "Warning: Elephant detected!",
            "status": "unread",
            "created_at": now,
            "acknowledged_at": None,
            "acknowledged_by": None,
        }
        inserted = False
        try:
            await db.detections.insert_one(detection)
            inserted = True
            await db.alerts.insert_one(alert)
        except DuplicateKeyError:
            if not inserted:
                (app.state.config.upload_dir / filename).unlink(missing_ok=True)
            existing = await db.detections.find_one({'event_id': str(event_id)})
            if existing:
                return await acknowledge(existing)
            raise
        except Exception:
            # An insert timeout can mean committed-but-unacknowledged. Retain evidence
            # rather than deleting a file that a durable document may reference.
            # A genuinely failed insert can leave an orphan for operator cleanup.
            raise
        worker = getattr(app.state, "notification_worker", None)
        await enqueue_notification_jobs(
            db,
            app.state.config,
            detection,
            alert,
            notify_event=getattr(worker, "wake", None),
            now=now,
        )
        logger.info(
            "alert_generated detection_id=%s confidence=%.3f", detection["_id"], body.confidence
        )
        await app.state.manager.broadcast(
            {
                "type": "elephant_alert",
                "data": {
                    "alert_id": str(alert["_id"]),
                    "detection_id": str(detection["_id"]),
                    "message": alert["message"],
                    **public(detection),
                    "detected_at": detection["detected_at"],
                    "image_url": detection["image_url"],
                },
            }
        )
        return public(detection), True
