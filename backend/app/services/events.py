import logging
from datetime import UTC, timedelta

from app.services.images import save_image
from app.utils.documents import public, utcnow
from bson import ObjectId
from fastapi import HTTPException

logger = logging.getLogger(__name__)


async def create_detection(app, body, event_id, image):
    db = app.state.db
    # One worker serializes create/delete operations. The unique event ID also makes retries safe.
    async with app.state.event_lock:
        existing = await db.detections.find_one({"event_id": str(event_id)})
        if existing:
            return public(existing), False
        settings = await db.settings.find_one({"_id": "global"})
        now = utcnow()
        if body.detected_at > now + timedelta(minutes=2) or body.detected_at < now - timedelta(
            days=1
        ):
            raise HTTPException(
                422, "Detection timestamp must be within the past day (2 minute clock tolerance)"
            )
        if not settings.get("camera_enabled", True):
            raise HTTPException(409, "Camera disabled")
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
            "detected_at": body.detected_at.astimezone(UTC),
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
        try:
            await db.detections.insert_one(detection)
            await db.alerts.insert_one(alert)
        except Exception:
            # Standalone MongoDB has no transactions. Best-effort compensation is documented.
            try:
                await db.alerts.delete_one({"_id": alert["_id"]})
                await db.detections.delete_one({"_id": detection["_id"]})
            finally:
                (app.state.config.upload_dir / filename).unlink(missing_ok=True)
            raise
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
