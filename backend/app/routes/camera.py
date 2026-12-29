"""Single-camera, in-memory preview and authorized timed pause controls."""

from time import monotonic

from app.auth.security import current_user, detector_key
from app.database import database
from app.services.camera_policy import (
    apply_maintenance_lock,
    apply_resume,
    apply_timed_pause,
    resolve_camera_policy,
)
from app.services.rate_limit import client_ip, enforce_limit
from app.utils.documents import public
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

router = APIRouter(tags=["Camera"])


def _clean_reason(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class CameraControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    reason: str | None = Field(default=None, max_length=200)
    unlock_maintenance: bool = False


class CameraPause(BaseModel):
    model_config = ConfigDict(extra="forbid")
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def non_empty_reason(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Pause reason must not be empty")
        return stripped


class CameraResume(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=200)
    unlock_maintenance: bool = False


class CameraMaintenance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    locked: StrictBool
    reason: str = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def non_empty_reason(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Maintenance reason must not be empty")
        return stripped


def _validated_duration(duration_minutes: int | None, config) -> int:
    duration = config.default_pause_minutes if duration_minutes is None else duration_minutes
    if duration < 1 or duration > config.max_pause_minutes:
        raise HTTPException(
            422,
            f"Pause duration must be between 1 and {config.max_pause_minutes} minutes",
        )
    return duration


def _policy_response(policy: dict) -> dict:
    return {
        "camera_enabled": policy["camera_enabled"],
        "pause_active": policy["pause_active"],
        "pause_started_at": policy["pause_started_at"],
        "pause_until": policy["pause_until"],
        "pause_remaining_seconds": policy["pause_remaining_seconds"],
        "pause_reason": policy["pause_reason"],
        "paused_by": policy["paused_by"],
        "maintenance_lock": policy["maintenance_lock"],
        "maintenance_reason": policy["maintenance_reason"],
        "maintenance_at": policy["maintenance_at"],
    }


@router.patch("/camera")
async def control(body: CameraControl, request: Request, user=Depends(current_user)):
    state = request.app.state
    reason = _clean_reason(body.reason)
    async with state.event_lock:
        if body.enabled:
            try:
                policy = await apply_resume(
                    state.db,
                    user=user,
                    reason=reason,
                    unlock_maintenance=body.unlock_maintenance,
                    app_state=state,
                )
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        else:
            if not reason:
                raise HTTPException(422, "A non-empty pause reason is required")
            duration = _validated_duration(body.duration_minutes, state.config)
            try:
                policy = await apply_timed_pause(
                    state.db,
                    user=user,
                    duration_minutes=duration,
                    reason=reason,
                    app_state=state,
                )
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
    await state.manager.broadcast({"type": "data_changed"})
    return _policy_response(policy)


@router.post("/camera/pause")
async def pause_camera(body: CameraPause, request: Request, user=Depends(current_user)):
    state = request.app.state
    limiter = getattr(state, "write_limiter", None)
    if limiter is not None:
        enforce_limit(limiter, f"write:{client_ip(request, state.config.trusted_proxy_ips)}")
    duration = _validated_duration(body.duration_minutes, state.config)
    async with state.event_lock:
        try:
            policy = await apply_timed_pause(
                state.db,
                user=user,
                duration_minutes=duration,
                reason=body.reason,
                app_state=state,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    await state.manager.broadcast({"type": "data_changed"})
    return _policy_response(policy)


@router.post("/camera/resume")
async def resume_camera(
    request: Request,
    body: CameraResume | None = None,
    user=Depends(current_user),
):
    state = request.app.state
    payload = body or CameraResume()
    async with state.event_lock:
        try:
            policy = await apply_resume(
                state.db,
                user=user,
                reason=_clean_reason(payload.reason),
                unlock_maintenance=payload.unlock_maintenance,
                app_state=state,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    await state.manager.broadcast({"type": "data_changed"})
    return _policy_response(policy)


@router.post("/camera/maintenance")
async def maintenance_camera(
    body: CameraMaintenance, request: Request, user=Depends(current_user)
):
    state = request.app.state
    async with state.event_lock:
        policy = await apply_maintenance_lock(
            state.db,
            user=user,
            locked=body.locked,
            reason=body.reason,
            app_state=state,
        )
    await state.manager.broadcast({"type": "data_changed"})
    return _policy_response(policy)


@router.get("/camera/audit", dependencies=[Depends(current_user)])
async def camera_audit(limit: int = Query(25, ge=1, le=100), db=Depends(database)):
    records = await db.camera_audit.find().sort("created_at", -1).limit(limit).to_list(length=limit)
    return {"items": [public(record) for record in records]}


@router.get("/camera/frame", dependencies=[Depends(current_user)])
async def frame(request: Request):
    state = request.app.state
    policy = await resolve_camera_policy(state.db, app_state=state)
    now = monotonic()
    state.preview_until = now + 4
    headers = {"Cache-Control": "no-store"}
    if not policy["camera_enabled"] or not state.preview or now - state.preview[0] > 2:
        state.preview = None
        return Response(status_code=204, headers=headers)
    return Response(state.preview[1], media_type="image/jpeg", headers=headers)


@router.post("/detector/preview", dependencies=[Depends(detector_key)])
async def preview(request: Request):
    state = request.app.state
    policy = await resolve_camera_policy(state.db, app_state=state)
    active = policy["camera_enabled"] and monotonic() < state.preview_until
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
    return {"active": active, "camera_enabled": policy["camera_enabled"]}
