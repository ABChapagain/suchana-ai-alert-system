"""Durable local acceptance boundary and validated settings authority cache."""

import hashlib
import json
import math
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


class Outbox:
    def __init__(self, path, max_events=1000, max_bytes=256 * 1024 * 1024):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_events, self.max_bytes = max_events, max_bytes
        self.lock = threading.RLock()
        self.last = {}
        self.last_wall = {}
        with self.db() as db:
            db.executescript(
                """CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, metadata TEXT NOT NULL, jpeg BLOB,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                retry_at REAL NOT NULL DEFAULT 0, error TEXT, accepted REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS cooldown (camera TEXT PRIMARY KEY, accepted REAL NOT NULL);"""
            )
            if "evidence_sha256" not in {r[1] for r in db.execute("PRAGMA table_info(events)")}:
                db.execute("ALTER TABLE events ADD COLUMN evidence_sha256 TEXT")

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=3)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute(f"PRAGMA max_page_count={max(64, self.max_bytes // 4096 + 64)}")
            with db:
                yield db
        finally:
            db.close()

    def accept(self, metadata, jpeg, cooldown, now=None, wall=None):
        now = time.monotonic() if now is None else now
        wall = time.time() if wall is None else wall
        allowed = {
            "event_id",
            "confidence",
            "elephants",
            "detected_at",
            "camera_source",
            "model_name",
        }
        if set(metadata) - allowed:
            raise ValueError("Unexpected metadata: credentials must never be queued")
        payload = json.dumps(metadata, sort_keys=True)
        camera = metadata["camera_source"]
        with self.lock, self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT metadata,evidence_sha256 FROM events WHERE id=?", (metadata["event_id"],)
            ).fetchone()
            if old:
                if old[0] != payload or (
                    old[1] and old[1] != hashlib.sha256(jpeg).hexdigest()
                ):
                    raise ValueError("Conflicting UUID")
                return False
            persisted = db.execute(
                "SELECT accepted FROM cooldown WHERE camera=?", (camera,)
            ).fetchone()
            elapsed = (
                now - self.last[camera]
                if camera in self.last and persisted and self.last_wall[camera] == persisted[0]
                else max(0, wall - persisted[0]) if persisted else float("inf")
            )
            if elapsed < cooldown:
                return False
            count, size = db.execute(
                "SELECT count(*),coalesce(sum(length(jpeg)+length(metadata)),0) FROM events WHERE status!='delivered'"
            ).fetchone()
            if count >= self.max_events or size + len(jpeg) + len(payload) > self.max_bytes:
                raise OSError("Durable queue saturated; event NOT accepted; restore capacity")
            db.execute(
                "INSERT INTO events(id,metadata,jpeg,status,accepted,evidence_sha256) VALUES(?,?,?,?,?,?)",
                (
                    metadata["event_id"],
                    payload,
                    jpeg,
                    "pending",
                    wall,
                    hashlib.sha256(jpeg).hexdigest(),
                ),
            )
            db.execute("INSERT OR REPLACE INTO cooldown VALUES(?,?)", (camera, wall))
            db.commit()  # Never consume in-process cooldown until durable commit succeeds.
            self.last[camera] = now
            self.last_wall[camera] = wall
            return True

    def due(self, now=None):
        with self.lock, self.db() as db:
            row = db.execute(
                "SELECT id,metadata,jpeg,attempts FROM events WHERE status='pending' AND retry_at<=? ORDER BY accepted LIMIT 1",
                (time.time() if now is None else now,),
            ).fetchone()
            return (row[0], json.loads(row[1]), row[2], row[3]) if row else None

    def outcome(self, identifier, status, error=None, retry_at=0):
        with self.lock, self.db() as db:
            db.execute(
                "UPDATE events SET status=?,error=?,retry_at=?,attempts=attempts+1,jpeg=CASE WHEN ?='delivered' THEN NULL ELSE jpeg END WHERE id=?",
                (status, error, retry_at, status, identifier),
            )
            db.execute(
                "DELETE FROM events WHERE status='delivered' AND id NOT IN (SELECT id FROM events WHERE status='delivered' ORDER BY accepted DESC LIMIT 1000)"
            )

    def stats(self):
        with self.lock, self.db() as db:
            counts = dict(db.execute("SELECT status,count(*) FROM events GROUP BY status"))
            oldest = db.execute(
                "SELECT min(accepted) FROM events WHERE status='pending'"
            ).fetchone()[0]
            return dict(
                counts, oldest_pending_age=max(0.0, time.time() - oldest) if oldest else 0.0
            )


@dataclass(frozen=True)
class AuthorityDecision:
    authorized: bool
    source: str  # "online" | "cached" | "expired" | "none"
    settings: tuple[float, int]
    reason: str | None = None
    pause_until: str | None = None
    maintenance_lock: bool = False


def _parse_iso_ts(value: str | None) -> float | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


class SettingsCache:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.value = None
        self.retrieved_monotonic: float | None = None
        try:
            raw = json.loads(self.path.read_text())
            self.validate(raw)
            self.value = raw
        except (OSError, ValueError, TypeError, KeyError):
            pass

    @staticmethod
    def validate(value):
        if value.get("schema") not in (1, 2) or type(value.get("camera_enabled")) is not bool:
            raise ValueError("Invalid authority cache")
        threshold, cooldown, retrieved = (
            value["confidence_threshold"],
            value["alert_cooldown_seconds"],
            value["retrieved_at"],
        )
        if not (
            math.isfinite(threshold)
            and 0.10 <= threshold <= 0.99
            and type(cooldown) is int
            and 1 <= cooldown <= 3600
            and math.isfinite(retrieved)
            and retrieved > 0
        ):
            raise ValueError("Invalid cached settings")
        if value.get("pause_until") is not None:
            _parse_iso_ts(str(value["pause_until"]))
        if value.get("maintenance_lock") is not None and type(value["maintenance_lock"]) is not bool:
            raise ValueError("Invalid maintenance_lock in cache")

    def save(self, data, wall_now: float | None = None, mono_now: float | None = None):
        retrieved_at = time.time() if wall_now is None else wall_now
        value = {
            "schema": 1,
            "confidence_threshold": float(data["confidence_threshold"]),
            "alert_cooldown_seconds": int(data["alert_cooldown_seconds"]),
            "camera_enabled": bool(data["camera_enabled"]),
            "pause_until": data.get("pause_until"),
            "pause_reason": data.get("pause_reason"),
            "maintenance_lock": bool(data.get("maintenance_lock", False)),
            "retrieved_at": retrieved_at,
        }
        self.validate(value)
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            with temp.open("w") as stream:
                json.dump(value, stream)
                stream.flush()
                os.fsync(stream.fileno())
            temp.replace(self.path)
            self.value = value
            self.retrieved_monotonic = time.monotonic() if mono_now is None else mono_now

    def evaluate_authority(
        self,
        max_age_seconds: int,
        default_settings: tuple[float, int],
        *,
        connected: bool = False,
        now_wall: float | None = None,
        now_mono: float | None = None,
    ) -> AuthorityDecision:
        with self.lock:
            value = self.value
            saved_mono = self.retrieved_monotonic
        if not value:
            return AuthorityDecision(
                authorized=False,
                source="none",
                settings=default_settings,
                reason="No authorized backend settings cached",
            )
        wall = time.time() if now_wall is None else now_wall
        mono = time.monotonic() if now_mono is None else now_mono
        settings = (value["confidence_threshold"], value["alert_cooldown_seconds"])
        maintenance_lock = bool(value.get("maintenance_lock", False))
        pause_until_str = value.get("pause_until")
        pause_reason = value.get("pause_reason")

        # Conservative clock check: backward wall-clock jumps (>60s) or forward jumps past max_age expire offline cache.
        wall_age = wall - value["retrieved_at"]
        clock_jump = wall_age < -60
        mono_expired = saved_mono is not None and (mono - saved_mono) > max_age_seconds
        wall_expired = wall_age > max_age_seconds
        if clock_jump or mono_expired or wall_expired:
            return AuthorityDecision(
                authorized=False,
                source="expired",
                settings=settings,
                reason="Cached authorization expired or clock changed; revalidation required",
                pause_until=pause_until_str,
                maintenance_lock=maintenance_lock,
            )

        source = "online" if connected else "cached"
        if maintenance_lock:
            return AuthorityDecision(
                authorized=False,
                source=source,
                settings=settings,
                reason=pause_reason or "Maintenance lock active",
                maintenance_lock=True,
            )

        pause_until_ts = _parse_iso_ts(pause_until_str)
        if pause_until_ts is not None:
            if wall < pause_until_ts:
                return AuthorityDecision(
                    authorized=False,
                    source=source,
                    settings=settings,
                    reason=pause_reason or "Timed administrative pause active",
                    pause_until=pause_until_str,
                )
            # Timed pause expired while cache is still fresh and no maintenance lock applies.
            return AuthorityDecision(
                authorized=True,
                source=source,
                settings=settings,
            )

        if not value["camera_enabled"]:
            return AuthorityDecision(
                authorized=False,
                source=source,
                settings=settings,
                reason=pause_reason or "Detection disabled by backend policy",
            )

        return AuthorityDecision(
            authorized=True,
            source=source,
            settings=settings,
        )
