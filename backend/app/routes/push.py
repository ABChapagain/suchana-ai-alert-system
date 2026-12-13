"""Browser subscriptions and encrypted, short-lived Web Push delivery."""

import base64
import hashlib
import hmac
import json
import logging
from urllib.parse import urlsplit

from app.auth.security import current_user
from app.database import database
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import APIRouter, Depends, Request
from py_vapid import Vapid
from pydantic import BaseModel, Field, field_validator
from pywebpush import WebPushException, webpush
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/push", tags=["Web Push"])
logger = logging.getLogger(__name__)


def signing_key(config):
    # Domain-separated key so the same installation survives server restarts.
    seed = hmac.digest(
        config.jwt_secret.get_secret_value().encode(), b"suchana/webpush/v1", "sha256"
    )
    return Vapid(ec.derive_private_key(int.from_bytes(seed), ec.SECP256R1()))


class Keys(BaseModel):
    auth: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")
    p256dh: str = Field(pattern=r"^[A-Za-z0-9_-]{87}$")


class Subscription(BaseModel):
    endpoint: str = Field(max_length=4096)
    keys: Keys

    @field_validator("endpoint")
    @classmethod
    def provider(cls, value):
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or url.netloc
            not in {
                "fcm.googleapis.com",
                "updates.push.services.mozilla.com",
                "web.push.apple.com",
                "push.services.mozilla.com",
                "wns2-bl2p.notify.windows.com",
            }
            or not url.path.startswith("/")
            or "\\" in value
        ):
            raise ValueError("Unsupported push provider")
        return value


@router.get("/key", dependencies=[Depends(current_user)])
async def key(request: Request):
    public = signing_key(request.app.state.config).public_key.public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    return {"key": base64.urlsafe_b64encode(public).decode().rstrip("=")}


@router.put("/subscription")
async def subscribe(body: Subscription, user=Depends(current_user), db=Depends(database)):
    identifier = hashlib.sha256(body.endpoint.encode()).hexdigest()
    await db.subscriptions.replace_one(
        {"_id": identifier}, {"user": user["_id"], "subscription": body.model_dump()}, upsert=True
    )
    return {"id": identifier}


@router.delete("/subscription/{identifier}", status_code=204)
async def unsubscribe(identifier: str, user=Depends(current_user), db=Depends(database)):
    await db.subscriptions.delete_one({"_id": identifier, "user": user["_id"]})


async def notify(state, detection):
    try:
        payload = json.dumps(
            {
                "id": detection["id"],
                "count": detection["elephant_count"],
                "confidence": detection["confidence"],
                "time": detection["detected_at"].isoformat(),
            }
        )
        async for row in state.db.subscriptions.find():
            if not await state.db.users.find_one({"_id": row["user"], "role": "admin"}):
                continue
            try:
                await run_in_threadpool(
                    webpush,
                    subscription_info=row["subscription"],
                    data=payload,
                    vapid_private_key=signing_key(state.config),
                    vapid_claims={"sub": state.config.vapid_subject},
                    ttl=120,
                    timeout=6,
                    headers={"Urgency": "high"},
                )
            except WebPushException as exc:
                code = getattr(exc.response, "status_code", None)
                if code in (404, 410):
                    await state.db.subscriptions.delete_one({"_id": row["_id"]})
                logger.warning("push_rejected status=%s", code)
            except Exception as exc:
                logger.warning("push_failed type=%s", type(exc).__name__)
    except Exception as exc:
        logger.warning("push_dispatch_failed type=%s", type(exc).__name__)
