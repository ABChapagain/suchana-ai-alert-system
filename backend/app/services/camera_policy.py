"""Authoritative camera pause, maintenance lock, migration, and audit policy."""

from datetime import UTC, datetime, timedelta

from app.utils.documents import utcnow
from bson import ObjectId
from pymongo import ReturnDocument


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


async def record_audit(
    db,
    action: str,
    *,
    actor_id: ObjectId | str | None = None,
    actor_name: str | None = None,
    reason: str | None = None,
    duration_minutes: int | None = None,
    pause_until: datetime | None = None,
    now: datetime | None = None,
):
    timestamp = now or utcnow()
    entry = {
        "_id": ObjectId(),
        "action": action,
        "actor_id": str(actor_id) if actor_id is not None else None,
        "actor_name": actor_name,
        "reason": reason,
        "duration_minutes": duration_minutes,
        "pause_until": as_utc(pause_until),
        "created_at": timestamp,
    }
    await db.camera_audit.insert_one(entry)
    return entry


async def resolve_camera_policy(db, app_state=None, now: datetime | None = None) -> dict:
    current = now or utcnow()
    settings = await db.settings.find_one({"_id": "global"})
    if not settings:
        return {
            "camera_enabled": True,
            "confidence_threshold": 0.35,
            "alert_cooldown_seconds": 30,
            "pause_active": False,
            "pause_started_at": None,
            "pause_until": None,
            "pause_remaining_seconds": None,
            "pause_reason": None,
            "paused_by": None,
            "maintenance_lock": False,
            "maintenance_reason": None,
            "maintenance_at": None,
            "updated_at": current,
            "updated_by": None,
        }

    # Safely migrate legacy indefinite disable without silently enabling detection.
    if (
        settings.get("camera_enabled") is False
        and settings.get("pause_until") is None
        and "maintenance_lock" not in settings
    ):
        migrated = await db.settings.find_one_and_update(
            {
                "_id": "global",
                "camera_enabled": False,
                "pause_until": None,
                "maintenance_lock": {"$exists": False},
            },
            {
                "$set": {
                    "maintenance_lock": True,
                    "maintenance_reason": "Migrated disabled camera configuration",
                    "maintenance_at": settings.get("updated_at") or current,
                    "maintenance_by": settings.get("updated_by"),
                    "maintenance_by_name": "System migration",
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if migrated:
            settings = migrated
            await record_audit(
                db,
                "migrate_legacy_disabled",
                actor_id=settings.get("updated_by"),
                actor_name="System migration",
                reason="Preserved existing disabled camera configuration under maintenance lock",
                now=current,
            )
        else:
            settings = await db.settings.find_one({"_id": "global"})

    maintenance_lock = bool(settings.get("maintenance_lock", False))
    pause_until = as_utc(settings.get("pause_until"))

    # Server-side automatic expiry of timed pause when no maintenance lock applies.
    if not maintenance_lock and pause_until is not None and current >= pause_until:
        expired = await db.settings.find_one_and_update(
            {
                "_id": "global",
                "maintenance_lock": {"$ne": True},
                "pause_until": {"$lte": current},
            },
            {
                "$set": {
                    "camera_enabled": True,
                    "pause_started_at": None,
                    "pause_until": None,
                    "pause_reason": None,
                    "paused_by": None,
                    "paused_by_name": None,
                    "updated_at": current,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if expired:
            await record_audit(
                db,
                "auto_resume",
                actor_id=None,
                actor_name="System",
                reason=settings.get("pause_reason") or "Timed pause expired",
                pause_until=pause_until,
                now=current,
            )
            settings = expired
            pause_until = None
            if app_state is not None:
                app_state.camera_enabled = True
                if hasattr(app_state, "manager"):
                    await app_state.manager.broadcast({"type": "data_changed"})
        else:
            settings = await db.settings.find_one({"_id": "global"})
            maintenance_lock = bool(settings.get("maintenance_lock", False))
            pause_until = as_utc(settings.get("pause_until"))

    pause_active = bool(not maintenance_lock and pause_until is not None and current < pause_until)
    remaining = (
        max(0, int((pause_until - current).total_seconds())) if pause_active and pause_until else None
    )
    camera_enabled = bool(not maintenance_lock and not pause_active and settings.get("camera_enabled", True))
    if app_state is not None:
        app_state.camera_enabled = camera_enabled

    return {
        **settings,
        "camera_enabled": camera_enabled,
        "pause_active": pause_active,
        "pause_started_at": as_utc(settings.get("pause_started_at")) if pause_active else None,
        "pause_until": pause_until if pause_active else None,
        "pause_remaining_seconds": remaining,
        "pause_reason": settings.get("pause_reason") if pause_active else None,
        "paused_by": settings.get("paused_by_name") if pause_active else None,
        "maintenance_lock": maintenance_lock,
        "maintenance_reason": settings.get("maintenance_reason") if maintenance_lock else None,
        "maintenance_at": as_utc(settings.get("maintenance_at")) if maintenance_lock else None,
        "maintenance_by": settings.get("maintenance_by_name") if maintenance_lock else None,
    }


async def apply_timed_pause(
    db,
    *,
    user: dict,
    duration_minutes: int,
    reason: str,
    app_state=None,
    now: datetime | None = None,
) -> dict:
    current = now or utcnow()
    existing = await resolve_camera_policy(db, app_state=app_state, now=current)
    if existing["maintenance_lock"]:
        raise ValueError("Maintenance lock is active; unlock maintenance before setting a timed pause")
    action = "extend_pause" if existing["pause_active"] else "pause"
    pause_until = current + timedelta(minutes=duration_minutes)
    actor_name = user.get("name") or user.get("email") or str(user["_id"])
    await db.settings.update_one(
        {"_id": "global"},
        {
            "$set": {
                "camera_enabled": False,
                "pause_started_at": existing["pause_started_at"] if action == "extend_pause" else current,
                "pause_until": pause_until,
                "pause_reason": reason,
                "paused_by": user["_id"],
                "paused_by_name": actor_name,
                "maintenance_lock": False,
                "updated_by": user["_id"],
                "updated_at": current,
            }
        },
    )
    await record_audit(
        db,
        action,
        actor_id=user["_id"],
        actor_name=actor_name,
        reason=reason,
        duration_minutes=duration_minutes,
        pause_until=pause_until,
        now=current,
    )
    if app_state is not None:
        app_state.camera_enabled = False
        app_state.preview = None
        app_state.preview_until = 0
    return await resolve_camera_policy(db, app_state=app_state, now=current)


async def apply_resume(
    db,
    *,
    user: dict,
    reason: str | None = None,
    unlock_maintenance: bool = False,
    app_state=None,
    now: datetime | None = None,
) -> dict:
    current = now or utcnow()
    existing = await resolve_camera_policy(db, app_state=app_state, now=current)
    if existing["maintenance_lock"] and not unlock_maintenance:
        raise ValueError("Maintenance lock is active; explicit maintenance unlock is required")
    actor_name = user.get("name") or user.get("email") or str(user["_id"])
    action = "unlock_maintenance" if existing["maintenance_lock"] else "resume"
    await db.settings.update_one(
        {"_id": "global"},
        {
            "$set": {
                "camera_enabled": True,
                "pause_started_at": None,
                "pause_until": None,
                "pause_reason": None,
                "paused_by": None,
                "paused_by_name": None,
                "maintenance_lock": False,
                "maintenance_reason": None,
                "maintenance_at": None,
                "maintenance_by": None,
                "maintenance_by_name": None,
                "updated_by": user["_id"],
                "updated_at": current,
            }
        },
    )
    await record_audit(
        db,
        action,
        actor_id=user["_id"],
        actor_name=actor_name,
        reason=reason or ("Maintenance unlocked" if action == "unlock_maintenance" else "Manual resume"),
        now=current,
    )
    if app_state is not None:
        app_state.camera_enabled = True
        app_state.preview = None
        app_state.preview_until = 0
    return await resolve_camera_policy(db, app_state=app_state, now=current)


async def apply_maintenance_lock(
    db,
    *,
    user: dict,
    locked: bool,
    reason: str,
    app_state=None,
    now: datetime | None = None,
) -> dict:
    if not locked:
        return await apply_resume(
            db, user=user, reason=reason, unlock_maintenance=True, app_state=app_state, now=now
        )
    current = now or utcnow()
    actor_name = user.get("name") or user.get("email") or str(user["_id"])
    await db.settings.update_one(
        {"_id": "global"},
        {
            "$set": {
                "camera_enabled": False,
                "maintenance_lock": True,
                "maintenance_reason": reason,
                "maintenance_at": current,
                "maintenance_by": user["_id"],
                "maintenance_by_name": actor_name,
                "pause_started_at": None,
                "pause_until": None,
                "pause_reason": None,
                "paused_by": None,
                "paused_by_name": None,
                "updated_by": user["_id"],
                "updated_at": current,
            }
        },
    )
    await record_audit(
        db,
        "maintenance_lock",
        actor_id=user["_id"],
        actor_name=actor_name,
        reason=reason,
        now=current,
    )
    if app_state is not None:
        app_state.camera_enabled = False
        app_state.preview = None
        app_state.preview_until = 0
    return await resolve_camera_policy(db, app_state=app_state, now=current)
