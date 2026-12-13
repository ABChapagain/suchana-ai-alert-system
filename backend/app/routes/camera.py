"""Single-camera, in-memory preview. Only active viewers request frames."""

from time import monotonic

from app.auth.security import current_user, detector_key
from app.utils.documents import utcnow
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StrictBool

router = APIRouter(tags=["Camera"])


class CameraControl(BaseModel):
    enabled: StrictBool


@router.patch("/camera")
async def control(body: CameraControl, request: Request, user=Depends(current_user)):
    state = request.app.state
    async with state.event_lock:
        await state.db.settings.update_one(
            {"_id": "global"},
            {
                "$set": {
                    "camera_enabled": body.enabled,
                    "updated_by": user["_id"],
                    "updated_at": utcnow(),
                }
            },
        )
        state.camera_enabled = body.enabled
        state.preview = None
        state.preview_until = 0
    await state.manager.broadcast({"type": "data_changed"})
    return {"camera_enabled": body.enabled}


@router.get("/camera/frame", dependencies=[Depends(current_user)])
async def frame(request: Request):
    state = request.app.state
    now = monotonic()
    state.preview_until = now + 4
    headers = {"Cache-Control": "no-store"}
    if not state.camera_enabled or not state.preview or now - state.preview[0] > 2:
        state.preview = None
        return Response(status_code=204, headers=headers)
    return Response(state.preview[1], media_type="image/jpeg", headers=headers)


@router.post("/detector/preview", dependencies=[Depends(detector_key)])
async def preview(request: Request):
    state = request.app.state
    active = state.camera_enabled and monotonic() < state.preview_until
    if active:
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 512000:
                raise HTTPException(413, "Frame too large")
        if data and state.camera_enabled:
            if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
                raise HTTPException(415, "Expected JPEG")
            state.preview = monotonic(), bytes(data)
    else:
        state.preview = None
    return {"active": active, "camera_enabled": state.camera_enabled}
