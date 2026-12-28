from datetime import timedelta

from app.auth.security import current_user, detector_key
from app.database import database
from app.schemas.requests import Heartbeat, SettingsPatch
from app.utils.documents import public, utcnow
from fastapi import APIRouter, Depends, Request
from pymongo import ReturnDocument

router = APIRouter(tags=["Settings and system"])


async def status_data(db, config):
    heartbeat = await db.system.find_one({"_id": "detector"})
    online = bool(
        heartbeat
        and utcnow() - heartbeat["last_heartbeat"]
        < timedelta(seconds=config.heartbeat_timeout_seconds)
    )
    return {
        "camera_enabled": (await db.settings.find_one({"_id": "global"})).get(
            "camera_enabled", True
        ),
        "detector_online": online,
        "monitoring_active": bool(online and heartbeat["monitoring_active"]),
        "last_heartbeat": heartbeat["last_heartbeat"] if heartbeat else None,
        "model_name": heartbeat["model_name"] if heartbeat else None,
        "camera_source": heartbeat["camera_source"] if heartbeat else None,
    }


@router.get("/settings", dependencies=[Depends(current_user)])
@router.get("/detector/settings", dependencies=[Depends(detector_key)])
async def settings(db=Depends(database)):
    value = public(await db.settings.find_one({"_id": "global"}))
    value.setdefault("camera_enabled", True)
    return value


@router.patch("/settings")
async def update_settings(
    body: SettingsPatch, request: Request, user=Depends(current_user), db=Depends(database)
):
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
    return await status_data(db, request.app.state.config)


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
        **await status_data(db, request.app.state.config),
    }
