from datetime import timedelta

from app.auth.security import current_user, detector_key
from app.database import database
from app.schemas.requests import Heartbeat, SettingsPatch
from app.services.camera_policy import resolve_camera_policy
from app.services.rate_limit import client_ip, enforce_limit
from app.utils.documents import public, utcnow
from fastapi import APIRouter, Depends, Request
from pymongo import ReturnDocument

router = APIRouter(tags=["Settings and system"])


async def status_data(db, config, app_state=None):
    now = utcnow()
    policy = await resolve_camera_policy(db, app_state=app_state, now=now)
    heartbeat = await db.system.find_one({"_id": "detector"})
    fresh = bool(
        heartbeat
        and now - heartbeat["last_heartbeat"] < timedelta(seconds=config.heartbeat_timeout_seconds)
    )
    shutting_down = bool(heartbeat and heartbeat.get("shutting_down"))
    online = fresh and not shutting_down
    if not online:
        detector_state = "offline"
    elif heartbeat.get("state"):
        detector_state = heartbeat["state"]
    else:
        detector_state = "active" if heartbeat.get("monitoring_active") else "paused"

    return {
        "camera_enabled": policy["camera_enabled"],
        "detector_online": online,
        "detector_state": detector_state,
        "monitoring_active": bool(online and heartbeat.get("monitoring_active")),
        "last_heartbeat": heartbeat["last_heartbeat"] if heartbeat else None,
        "model_name": heartbeat.get("model_name") if heartbeat else None,
        "camera_source": heartbeat.get("camera_source") if heartbeat else None,
        "detector_id": heartbeat.get("detector_id") if heartbeat else None,
        "model_profile": heartbeat.get("model_profile") if heartbeat else None,
        "source_type": heartbeat.get("source_type") if heartbeat else None,
        "detection_enabled": heartbeat.get("detection_enabled") if heartbeat else None,
        "camera_healthy": bool(online and heartbeat.get("camera_healthy")) if heartbeat and heartbeat.get("camera_healthy") is not None else None,
        "inference_ready": bool(online and heartbeat.get("inference_ready")) if heartbeat and heartbeat.get("inference_ready") is not None else None,
        "backend_connected": bool(online and heartbeat.get("backend_connected")) if heartbeat and heartbeat.get("backend_connected") is not None else None,
        "queue_healthy": heartbeat.get("queue_healthy") if heartbeat else None,
        "last_frame_at": heartbeat.get("last_frame_at") if heartbeat else None,
        "last_inference_at": heartbeat.get("last_inference_at") if heartbeat else None,
        "last_settings_at": heartbeat.get("last_settings_at") if heartbeat else None,
        "settings_source": heartbeat.get("settings_source") if heartbeat else None,
        "pending_events": heartbeat.get("pending_events", 0) if heartbeat else 0,
        "rejected_events": heartbeat.get("rejected_events", 0) if heartbeat else 0,
        "oldest_pending_age_seconds": heartbeat.get("oldest_pending_age_seconds", 0.0) if heartbeat else 0.0,
        "last_error": heartbeat.get("last_error") if heartbeat else None,
        "heartbeat_timeout_seconds": config.heartbeat_timeout_seconds,
        "pause_active": policy["pause_active"],
        "pause_started_at": policy["pause_started_at"],
        "pause_until": policy["pause_until"],
        "pause_remaining_seconds": policy["pause_remaining_seconds"],
        "pause_reason": policy["pause_reason"],
        "paused_by": policy["paused_by"],
        "maintenance_lock": policy["maintenance_lock"],
        "maintenance_reason": policy["maintenance_reason"],
        "maintenance_at": policy["maintenance_at"],
        "default_pause_minutes": config.default_pause_minutes,
        "max_pause_minutes": config.max_pause_minutes,
    }


@router.get("/settings", dependencies=[Depends(current_user)])
@router.get("/detector/settings", dependencies=[Depends(detector_key)])
async def settings(request: Request, db=Depends(database)):
    policy = await resolve_camera_policy(db, app_state=request.app.state)
    result = public(policy)
    result["server_time"] = utcnow()
    result["default_pause_minutes"] = request.app.state.config.default_pause_minutes
    result["max_pause_minutes"] = request.app.state.config.max_pause_minutes
    return result


@router.patch("/settings")
async def update_settings(
    body: SettingsPatch, request: Request, user=Depends(current_user), db=Depends(database)
):
    limiter = getattr(request.app.state, "write_limiter", None)
    if limiter is not None:
        enforce_limit(limiter, f"write:{client_ip(request, request.app.state.config.trusted_proxy_ips)}")
    await resolve_camera_policy(db, app_state=request.app.state)
    result = await db.settings.find_one_and_update(
        {"_id": "global"},
        {"$set": {**body.model_dump(), "updated_at": utcnow(), "updated_by": user["_id"]}},
        return_document=ReturnDocument.AFTER,
    )
    await request.app.state.manager.broadcast({"type": "settings_changed"})
    return public(result)


@router.post("/detector/heartbeat", dependencies=[Depends(detector_key)])
async def heartbeat(body: Heartbeat, db=Depends(database)):
    await db.system.update_one(
        {"_id": "detector"},
        {"$set": {**body.model_dump(), "last_heartbeat": utcnow()}},
        upsert=True,
    )
    return {"ok": True}


@router.get("/system/status", dependencies=[Depends(current_user)])
async def status(request: Request, db=Depends(database)):
    return await status_data(db, request.app.state.config, app_state=request.app.state)


@router.get("/dashboard/summary", dependencies=[Depends(current_user)])
async def summary(request: Request, db=Depends(database)):
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "total_detections": await db.detections.count_documents({}),
        "detections_today": await db.detections.count_documents({"detected_at": {"$gte": today}}),
        "total_alerts": await db.alerts.count_documents({}),
        "unread_alerts": await db.alerts.count_documents({"status": "unread"}),
        "latest_detection": public(await db.detections.find_one(sort=[("detected_at", -1)])),
        "today_timezone": "UTC",
        **await status_data(db, request.app.state.config, app_state=request.app.state),
    }
