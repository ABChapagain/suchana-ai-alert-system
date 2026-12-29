"""Durable MongoDB notification outbox and bounded concurrent Push dispatch worker."""

import asyncio
import json
import logging
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import requests
from app.utils.documents import utcnow
from bson import ObjectId
from pymongo import ASCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pywebpush import WebPushException

logger = logging.getLogger(__name__)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _retry_delay(attempt: int, retry_after: str | None = None, jitter=random.random) -> float:
    if retry_after is not None:
        try:
            parsed = int(float(retry_after.strip()))
            if 1 <= parsed <= 300:
                return float(parsed)
        except (ValueError, TypeError):
            pass
    return min(300.0, 2.0 ** min(attempt, 7)) * (0.75 + jitter() * 0.25)


async def enqueue_notification_jobs(
    db,
    config,
    detection: dict,
    alert: dict,
    *,
    notify_event: asyncio.Event | None = None,
    now: datetime | None = None,
) -> int:
    """Persist one idempotent notification job per active admin subscription."""
    current = now or utcnow()
    event_id = str(detection["event_id"])
    detection_id = str(detection["_id"])
    alert_id = str(alert["_id"])
    detected_at = _as_utc(detection["detected_at"])
    expires_at = current + timedelta(seconds=config.notification_ttl_seconds)

    created = 0
    async for sub in db.subscriptions.find():
        admin = await db.users.find_one({"_id": sub["user"], "role": "admin"})
        if not admin:
            continue
        doc = {
            "_id": ObjectId(),
            "event_id": event_id,
            "detection_id": detection_id,
            "alert_id": alert_id,
            "subscription_id": sub["_id"],
            "user_id": sub["user"],
            "payload": {
                "id": detection_id,
                "event_id": event_id,
                "alert_id": alert_id,
                "count": detection.get("elephant_count"),
                "confidence": detection["confidence"],
                "time": detected_at.isoformat(),
            },
            "status": "pending",
            "attempts": 0,
            "next_attempt_at": current,
            "expires_at": expires_at,
            "claimed_by": None,
            "claim_expires_at": None,
            "last_error": None,
            "last_status_code": None,
            "created_at": current,
            "updated_at": current,
            "completed_at": None,
        }
        try:
            res = await db.notification_jobs.update_one(
                {"event_id": event_id, "subscription_id": sub["_id"]},
                {"$setOnInsert": doc},
                upsert=True,
            )
            if res.upserted_id is not None:
                created += 1
        except DuplicateKeyError:
            pass
    if notify_event is not None and created > 0:
        notify_event.set()
    await db.alerts.update_one(
        {"_id": alert["_id"]}, {"$set": {"notification_enqueued": True}}
    )
    return created


async def reconcile_missing_jobs(
    db,
    config,
    *,
    notify_event: asyncio.Event | None = None,
    now: datetime | None = None,
    limit: int = 50,
) -> int:
    """Autonomously repair notification jobs for recent alerts that lack them after a crash."""
    current = now or utcnow()
    cutoff = current - timedelta(seconds=config.notification_ttl_seconds)
    repaired = 0
    cursor = (
        db.alerts.find(
            {"notification_enqueued": {"$ne": True}, "created_at": {"$gte": cutoff}}
        )
        .sort("created_at", ASCENDING)
        .limit(limit)
    )
    async for alert in cursor:
        detection = await db.detections.find_one({"_id": alert["detection_id"]})
        if detection is None:
            await db.alerts.update_one(
                {"_id": alert["_id"]}, {"$set": {"notification_enqueued": True}}
            )
            continue
        repaired += await enqueue_notification_jobs(
            db, config, detection, alert, notify_event=notify_event, now=current
        )
    return repaired


async def claim_next_job(
    db, worker_id: str, claim_seconds: int, now: datetime | None = None
) -> dict | None:
    current = now or utcnow()
    claim_until = current + timedelta(seconds=claim_seconds)
    return await db.notification_jobs.find_one_and_update(
        {
            "$or": [
                {"status": "pending", "next_attempt_at": {"$lte": current}},
                {"status": "claimed", "claim_expires_at": {"$lte": current}},
            ]
        },
        {
            "$set": {
                "status": "claimed",
                "claimed_by": worker_id,
                "claim_expires_at": claim_until,
                "updated_at": current,
            }
        },
        sort=[("next_attempt_at", ASCENDING), ("created_at", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )


class NotificationWorker:
    """Background worker draining durable notification jobs with bounded concurrency."""

    def __init__(self, state):
        self.state = state
        self.config = state.config
        self.db = state.db
        self.worker_id = f"push-worker-{uuid4().hex[:8]}"
        self.wake = asyncio.Event()
        self.stop_event = asyncio.Event()
        self._drain_lock = asyncio.Lock()
        self.semaphore = asyncio.Semaphore(self.config.push_max_concurrency)
        self.executor = ThreadPoolExecutor(
            max_workers=self.config.push_max_concurrency, thread_name_prefix="suchana-push"
        )
        self.tasks: set[asyncio.Task] = set()
        self._loop_task: asyncio.Task | None = None
        self.metrics = {
            "completed": 0,
            "retried": 0,
            "expired": 0,
            "rejected": 0,
            "stale_removed": 0,
        }

    def start(self):
        if self._loop_task is None:
            self._loop_task = asyncio.create_task(self._run())

    async def stop(self):
        self.stop_event.set()
        self.wake.set()
        if self._loop_task is not None:
            try:
                await asyncio.wait_for(self._loop_task, timeout=5)
            except TimeoutError:
                self._loop_task.cancel()
        if self.tasks:
            await asyncio.gather(*list(self.tasks), return_exceptions=True)
        self.executor.shutdown(wait=False)

    async def _send_job(self, job: dict, now: datetime | None = None):
        from app.routes import push as push_routes

        current = now or utcnow()
        expires_at = _as_utc(job["expires_at"])
        if current >= expires_at:
            await self.db.notification_jobs.update_one(
                {"_id": job["_id"], "status": "claimed"},
                {
                    "$set": {
                        "status": "expired",
                        "claimed_by": None,
                        "claim_expires_at": None,
                        "last_error": "Notification TTL expired",
                        "updated_at": current,
                    }
                },
            )
            self.metrics["expired"] += 1
            return

        sub = await self.db.subscriptions.find_one({"_id": job["subscription_id"]})
        if not sub:
            await self.db.notification_jobs.update_one(
                {"_id": job["_id"], "status": "claimed"},
                {
                    "$set": {
                        "status": "rejected",
                        "claimed_by": None,
                        "claim_expires_at": None,
                        "last_error": "Subscription no longer exists",
                        "updated_at": current,
                    }
                },
            )
            self.metrics["rejected"] += 1
            return

        detected_at = datetime.fromisoformat(job["payload"]["time"])
        age_seconds = max(0, int((current - _as_utc(detected_at)).total_seconds()))
        payload = json.dumps(
            {
                **job["payload"],
                "delayed": age_seconds >= self.config.push_delayed_threshold_seconds,
                "age_seconds": age_seconds,
            }
        )

        loop = asyncio.get_running_loop()
        attempts = int(job.get("attempts", 0)) + 1
        try:
            vapid_key = push_routes.signing_key(self.config)

            def _dispatch():
                session = requests.Session()
                session.max_redirects = 0
                try:
                    return push_routes.webpush(
                        subscription_info=sub["subscription"],
                        data=payload,
                        vapid_private_key=vapid_key,
                        vapid_claims={"sub": self.config.vapid_subject},
                        ttl=max(30, int((expires_at - current).total_seconds())),
                        timeout=6,
                        headers={"Urgency": "high"},
                        requests_session=session,
                    )
                finally:
                    session.close()

            await loop.run_in_executor(self.executor, _dispatch)
            await self.db.notification_jobs.update_one(
                {"_id": job["_id"], "status": "claimed"},
                {
                    "$set": {
                        "status": "completed",
                        "attempts": attempts,
                        "claimed_by": None,
                        "claim_expires_at": None,
                        "last_error": None,
                        "last_status_code": 201,
                        "completed_at": current,
                        "updated_at": current,
                    }
                },
            )
            self.metrics["completed"] += 1
        except WebPushException as exc:
            resp = getattr(exc, "response", None)
            code = getattr(resp, "status_code", None)
            headers = getattr(resp, "headers", {}) or {}
            retry_after = headers.get("Retry-After") if hasattr(headers, "get") else None
            if code in (404, 410):
                await self.db.subscriptions.delete_one({"_id": sub["_id"]})
                await self.db.notification_jobs.update_one(
                    {"_id": job["_id"], "status": "claimed"},
                    {
                        "$set": {
                            "status": "rejected",
                            "attempts": attempts,
                            "claimed_by": None,
                            "claim_expires_at": None,
                            "last_error": f"Stale subscription HTTP {code}",
                            "last_status_code": code,
                            "updated_at": current,
                        }
                    },
                )
                self.metrics["stale_removed"] += 1
                self.metrics["rejected"] += 1
                logger.info("push_stale_subscription_removed sub_id=%s status=%s", sub["_id"][:12], code)
            elif code in (401, 403):
                # Invalid VAPID configuration/auth: do NOT delete the user's subscription.
                delay = _retry_delay(attempts)
                next_at = current + timedelta(seconds=delay)
                new_status = "expired" if next_at >= expires_at else "pending"
                await self.db.notification_jobs.update_one(
                    {"_id": job["_id"], "status": "claimed"},
                    {
                        "$set": {
                            "status": new_status,
                            "attempts": attempts,
                            "next_attempt_at": next_at,
                            "claimed_by": None,
                            "claim_expires_at": None,
                            "last_error": f"VAPID auth rejected HTTP {code}",
                            "last_status_code": code,
                            "updated_at": current,
                        }
                    },
                )
                self.metrics["expired" if new_status == "expired" else "retried"] += 1
                logger.warning("push_vapid_rejected status=%s", code)
            elif code is None or code == 429 or code >= 500:
                delay = _retry_delay(attempts, retry_after=retry_after)
                next_at = current + timedelta(seconds=delay)
                new_status = "expired" if next_at >= expires_at else "pending"
                await self.db.notification_jobs.update_one(
                    {"_id": job["_id"], "status": "claimed"},
                    {
                        "$set": {
                            "status": new_status,
                            "attempts": attempts,
                            "next_attempt_at": next_at,
                            "claimed_by": None,
                            "claim_expires_at": None,
                            "last_error": f"Transient push failure HTTP {code or 'network'}",
                            "last_status_code": code,
                            "updated_at": current,
                        }
                    },
                )
                self.metrics["expired" if new_status == "expired" else "retried"] += 1
                logger.warning("push_transient_failure status=%s retry_in=%.1fs", code, delay)
            else:
                await self.db.notification_jobs.update_one(
                    {"_id": job["_id"], "status": "claimed"},
                    {
                        "$set": {
                            "status": "rejected",
                            "attempts": attempts,
                            "claimed_by": None,
                            "claim_expires_at": None,
                            "last_error": f"Permanent push rejection HTTP {code}",
                            "last_status_code": code,
                            "updated_at": current,
                        }
                    },
                )
                self.metrics["rejected"] += 1
                logger.warning("push_permanent_rejection status=%s", code)
        except Exception as exc:
            delay = _retry_delay(attempts)
            next_at = current + timedelta(seconds=delay)
            new_status = "expired" if next_at >= expires_at else "pending"
            await self.db.notification_jobs.update_one(
                {"_id": job["_id"], "status": "claimed"},
                {
                    "$set": {
                        "status": new_status,
                        "attempts": attempts,
                        "next_attempt_at": next_at,
                        "claimed_by": None,
                        "claim_expires_at": None,
                        "last_error": f"Push error {type(exc).__name__}",
                        "updated_at": current,
                    }
                },
            )
            self.metrics["expired" if new_status == "expired" else "retried"] += 1
            logger.warning("push_failed type=%s retry_in=%.1fs", type(exc).__name__, delay)

    async def drain_once(self, now: datetime | None = None) -> int:
        """Reconcile any crash-window alerts and dispatch due jobs with bounded concurrency."""
        async with self._drain_lock:
            await reconcile_missing_jobs(self.db, self.config, notify_event=self.wake, now=now)
            dispatched = 0
            pending_tasks: list[asyncio.Task] = []
            while not self.stop_event.is_set():
                await self.semaphore.acquire()
                job = await claim_next_job(self.db, self.worker_id, self.config.push_claim_seconds, now=now)
                if job is None:
                    self.semaphore.release()
                    break
                dispatched += 1

                async def _runner(j=job):
                    try:
                        await self._send_job(j, now=now)
                    finally:
                        self.semaphore.release()

                task = asyncio.create_task(_runner())
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)
                pending_tasks.append(task)
            if pending_tasks:
                await asyncio.gather(*pending_tasks, return_exceptions=True)
            return dispatched

    async def _run(self):
        while not self.stop_event.is_set():
            try:
                await self.drain_once()
            except Exception:
                logger.exception("notification_worker_loop_error")
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=2.0)
            except TimeoutError:
                pass
