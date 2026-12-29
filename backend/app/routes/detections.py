import re
from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import UUID

from app.auth.security import current_user, detector_key
from app.database import database
from app.routes.push import notify
from app.schemas.requests import DetectionInput, Elephant
from app.services.events import create_detection
from app.services.images import read_image
from app.services.rate_limit import client_ip, enforce_limit
from app.utils.documents import object_id, public
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import AwareDatetime, TypeAdapter, ValidationError

router = APIRouter(tags=["Detections"])


@router.post("/detector/detections", status_code=201, dependencies=[Depends(detector_key)])
async def upload_detection(
    background: BackgroundTasks,
    request: Request,
    response: Response,
    event_id: Annotated[UUID, Form()],
    confidence: Annotated[float, Form(ge=0, le=1, allow_inf_nan=False)],
    detected_at: Annotated[AwareDatetime, Form()],
    camera_source: Annotated[str, Form(min_length=1, max_length=100)],
    model_name: Annotated[str, Form(min_length=1, max_length=120)],
    image: Annotated[UploadFile, File()],
    elephants: Annotated[str | None, Form(max_length=64000)] = None,
):
    limiter = getattr(request.app.state, "detection_limiter", None)
    if limiter is not None:
        enforce_limit(limiter, f"det:{client_ip(request, request.app.state.config.trusted_proxy_ips)}")
    data = await read_image(image, request.app.state.config.max_upload_bytes)
    boxes = None
    if elephants is not None:
        try:
            boxes = TypeAdapter(list[Elephant]).validate_json(elephants)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid elephant measurements") from exc
        with Image.open(BytesIO(data)) as capture:
            width, height = capture.size
        if (
            not boxes
            or len(boxes) > 300
            or any(b.x + b.width > width or b.y + b.height > height for b in boxes)
        ):
            raise HTTPException(422, "Invalid elephant count or box outside image")
        confidence = max(b.confidence for b in boxes)
    body = DetectionInput(
        elephants=boxes,
        confidence=confidence,
        detected_at=detected_at,
        camera_source=camera_source,
        model_name=model_name,
    )
    result, created = await create_detection(request.app, body, event_id, data)
    if not created:
        response.status_code = 200
    worker = getattr(request.app.state, "notification_worker", None)
    if worker is not None:
        background.add_task(worker.drain_once)
    elif created:
        background.add_task(notify, request.app.state, result)
    return result


@router.get("/detections", dependencies=[Depends(current_user)])
async def detections(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db=Depends(database)
):
    query = {}
    records = (
        await db.detections.find(query)
        .sort([("detected_at", -1), ("_id", -1)])
        .skip((page - 1) * page_size)
        .limit(page_size)
        .to_list(length=page_size)
    )
    return {
        "items": [public(record) for record in records],
        "page": page,
        "page_size": page_size,
        "total": await db.detections.count_documents(query),
    }


@router.get("/detections/{record_id}", dependencies=[Depends(current_user)])
async def detail(record_id: str, db=Depends(database)):
    detection = await db.detections.find_one({"_id": object_id(record_id)})
    if not detection:
        raise HTTPException(404, "Detection not found")
    alert = await db.alerts.find_one({"detection_id": detection["_id"]})
    return {**public(detection), "alert": public(alert)}


@router.delete("/detections/{record_id}", status_code=204, dependencies=[Depends(current_user)])
async def delete_detection(record_id: str, request: Request, db=Depends(database)):
    async with request.app.state.event_lock:
        detection = await db.detections.find_one({"_id": object_id(record_id)})
        if not detection:
            raise HTTPException(404, "Detection not found")
        await db.alerts.delete_many({"detection_id": detection["_id"]})
        await db.detections.delete_one({"_id": detection["_id"]})
        path = request.app.state.config.upload_dir / Path(detection["image_url"]).name
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise HTTPException(503, "Record deleted but image cleanup failed") from exc
    await request.app.state.manager.broadcast({"type": "data_changed"})


@router.get("/media/{filename}", dependencies=[Depends(current_user)])
async def media(filename: str, request: Request):
    if not re.fullmatch(r"[a-f0-9]{32}\.jpg", filename):
        raise HTTPException(404, "Image not found")
    path = request.app.state.config.upload_dir / filename
    if not path.is_file():
        raise HTTPException(404, "Image not found")
    return FileResponse(
        path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
    )
