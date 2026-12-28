from datetime import UTC, datetime

from bson import ObjectId
from fastapi import HTTPException


def utcnow() -> datetime:
    return datetime.now(UTC)


def object_id(value: str) -> ObjectId:
    if not ObjectId.is_valid(value):
        raise HTTPException(422, "Invalid record ID")
    return ObjectId(value)


def public(document: dict | None) -> dict | None:
    if document is None:
        return None
    result = {
        ("id" if key == "_id" else key): value
        for key, value in document.items()
        if key not in {"password_hash", "event_id", "payload_sha256"}
    }
    return {
        key: str(value) if isinstance(value, ObjectId) else value for key, value in result.items()
    }
