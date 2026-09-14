from typing import Literal

from app.auth.security import current_user
from app.database import database
from app.utils.documents import object_id, public, utcnow
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pymongo import ReturnDocument

router = APIRouter(prefix="/alerts", tags=["Alerts"], dependencies=[Depends(current_user)])


async def list_alerts(db, page, page_size, status=None):
    query = {"status": status} if status else {}
    records = (
        await db.alerts.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .skip((page - 1) * page_size)
        .limit(page_size)
        .to_list(length=page_size)
    )
    ids = [record["detection_id"] for record in records]
    detections = await db.detections.find({"_id": {"$in": ids}}).to_list(length=page_size)
    by_id = {record["_id"]: public(record) for record in detections}
    return {
        "items": [
            {**public(record), "detection": by_id.get(record["detection_id"])} for record in records
        ],
        "page": page,
        "page_size": page_size,
        "total": await db.alerts.count_documents(query),
    }


@router.get("")
async def alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Literal["unread", "acknowledged"] | None = None,
    db=Depends(database),
):
    return await list_alerts(db, page, page_size, status)


@router.get("/unread")
async def unread(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db=Depends(database)
):
    return await list_alerts(db, page, page_size, "unread")


@router.patch("/{record_id}/acknowledge")
async def acknowledge(
    record_id: str, request: Request, user=Depends(current_user), db=Depends(database)
):
    record = await db.alerts.find_one_and_update(
        {"_id": object_id(record_id), "status": "unread"},
        {
            "$set": {
                "status": "acknowledged",
                "acknowledged_at": utcnow(),
                "acknowledged_by": user["_id"],
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    if record is None:
        record = await db.alerts.find_one({"_id": object_id(record_id)})
    if not record:
        raise HTTPException(404, "Alert not found")
    await request.app.state.manager.broadcast({"type": "data_changed"})
    return public(record)
