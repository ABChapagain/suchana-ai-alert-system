import logging

from fastapi import Request
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient

from app.utils.documents import utcnow

logger = logging.getLogger(__name__)


async def connect(config):
    client = AsyncMongoClient(
        config.mongodb_uri.get_secret_value(), tz_aware=True, serverSelectionTimeoutMS=3000
    )
    try:
        await client.admin.command("ping")
        db = client[config.mongodb_database]
        await db.users.create_index("email", unique=True)
        await db.detections.create_index([("detected_at", DESCENDING)])
        await db.detections.create_index([("camera_source", ASCENDING), ("created_at", DESCENDING)])
        await db.detections.create_index("event_id", unique=True)
        await db.alerts.create_index([("created_at", DESCENDING)])
        await db.alerts.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
        await db.alerts.create_index("detection_id", unique=True)
        await db.camera_audit.create_index([("created_at", DESCENDING)])
        await db.subscriptions.create_index("user")
        await db.notification_jobs.create_index(
            [("event_id", ASCENDING), ("subscription_id", ASCENDING)], unique=True
        )
        await db.notification_jobs.create_index(
            [("status", ASCENDING), ("next_attempt_at", ASCENDING)]
        )
        await db.notification_jobs.create_index(
            [("status", ASCENDING), ("claim_expires_at", ASCENDING)]
        )
        await db.settings.update_one(
            {"_id": "global"},
            {
                "$setOnInsert": {
                    "confidence_threshold": 0.35,
                    "alert_cooldown_seconds": 30,
                    "updated_at": utcnow(),
                    "updated_by": None,
                }
            },
            upsert=True,
        )
        logger.info("database_connected")
        return client, db
    except Exception:
        await client.close()
        raise


def database(request: Request):
    return request.app.state.db
