"""Browser subscriptions, SSRF-hardened endpoint validation, and VAPID key derivation."""

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import logging
import re
from urllib.parse import urlsplit

from app.auth.security import current_user
from app.database import database
from app.services.rate_limit import client_ip, enforce_limit
from app.utils.documents import utcnow
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import APIRouter, Depends, HTTPException, Request
from py_vapid import Vapid
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pymongo.errors import DuplicateKeyError
from pywebpush import WebPushException, webpush  # noqa: F401

router = APIRouter(prefix="/push", tags=["Web Push"])
logger = logging.getLogger(__name__)

_ALLOWED_EXACT_HOSTS = {
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
}
_WNS_HOST_RE = re.compile(r"^[a-z0-9-]{1,32}\.notify\.windows\.com$")


def signing_key(config):
    # Domain-separated key so the same installation survives server restarts.
    seed = hmac.digest(
        config.jwt_secret.get_secret_value().encode(), b"suchana/webpush/v1", "sha256"
    )
    return Vapid(ec.derive_private_key(int.from_bytes(seed), ec.SECP256R1()))


def validate_push_endpoint(value: str) -> str:
    if not value or "\\" in value or any(ch.isspace() for ch in value):
        raise ValueError("Invalid push endpoint URL")
    url = urlsplit(value)
    if url.scheme != "https":
        raise ValueError("Push endpoint must use HTTPS")
    if url.username is not None or url.password is not None or url.port is not None:
        raise ValueError("Push endpoint must not include credentials or custom ports")
    if url.fragment:
        raise ValueError("Push endpoint must not include a URL fragment")
    host = (url.hostname or "").lower().rstrip(".")
    if not host:
        raise ValueError("Push endpoint host is required")
    try:
        ipaddress.ip_address(host)
        raise ValueError("IP-literal push endpoints are not permitted")
    except ValueError as exc:
        if "IP-literal" in str(exc):
            raise
    if not url.path.startswith("/"):
        raise ValueError("Push endpoint path must start with /")
    if host not in _ALLOWED_EXACT_HOSTS and not _WNS_HOST_RE.match(host):
        raise ValueError("Unsupported push provider")
    return value


class Keys(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auth: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")
    p256dh: str = Field(pattern=r"^[A-Za-z0-9_-]{87}$")


class Subscription(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(min_length=16, max_length=4096)
    keys: Keys

    @field_validator("endpoint")
    @classmethod
    def provider(cls, value):
        return validate_push_endpoint(value)


@router.get("/key", dependencies=[Depends(current_user)])
async def key(request: Request):
    public = signing_key(request.app.state.config).public_key.public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    return {"key": base64.urlsafe_b64encode(public).decode().rstrip("=")}


@router.put("/subscription")
async def subscribe(
    body: Subscription, request: Request, user=Depends(current_user), db=Depends(database)
):
    limiter = getattr(request.app.state, "write_limiter", None)
    if limiter is not None:
        enforce_limit(limiter, f"push:{client_ip(request, request.app.state.config.trusted_proxy_ips)}")
    identifier = hashlib.sha256(body.endpoint.encode()).hexdigest()
    now = utcnow()
    lock = getattr(request.app.state, "subscription_lock", None)
    if lock is None:
        lock = request.app.state.subscription_lock = asyncio.Lock()

    async with lock:
        existing = await db.subscriptions.find_one({"_id": identifier})
        if existing:
            if existing["user"] != user["_id"]:
                raise HTTPException(409, "Push endpoint is already registered to another account")
            await db.subscriptions.update_one(
                {"_id": identifier, "user": user["_id"]},
                {"$set": {"subscription": body.model_dump(), "updated_at": now}},
            )
            return {"id": identifier}

        cap = request.app.state.config.max_subscriptions_per_user
        count = await db.subscriptions.count_documents({"user": user["_id"]})
        if count >= cap:
            raise HTTPException(
                409,
                f"Maximum of {cap} active push subscriptions reached; remove an unused device first",
            )
        try:
            await db.subscriptions.insert_one(
                {
                    "_id": identifier,
                    "user": user["_id"],
                    "subscription": body.model_dump(),
                    "created_at": now,
                    "updated_at": now,
                }
            )
        except DuplicateKeyError as exc:
            raise HTTPException(409, "Push endpoint conflict; retry") from exc
    return {"id": identifier}


@router.delete("/subscription/{identifier}", status_code=204)
async def unsubscribe(identifier: str, user=Depends(current_user), db=Depends(database)):
    await db.subscriptions.delete_one({"_id": identifier, "user": user["_id"]})


async def notify(state, detection):
    """Compatibility wrapper draining durable notification jobs."""
    worker = getattr(state, "notification_worker", None)
    if worker is not None:
        await worker.drain_once()
