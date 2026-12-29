"""Phase 5 regression tests: durable notifications, push security, rate limits, upload guard, and JWT."""

import asyncio
import io
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import jwt
from app.auth.security import password_hash
from app.main import create_app
from app.routes import push as push_routes
from app.services.notifications import NotificationWorker, claim_next_job
from app.services.rate_limit import SlidingWindowLimiter
from app.utils.documents import utcnow
from fastapi.testclient import TestClient
from PIL import Image
from pywebpush import WebPushException

DETECTOR_KEY = "test-detector-" + "b" * 40


def _valid_sub(suffix: str = "1", host: str = "fcm.googleapis.com") -> dict:
    return {
        "endpoint": f"https://{host}/fcm/send/dev-{suffix}",
        "keys": {"auth": "a" * 22, "p256dh": "b" * 87},
    }


def test_subscription_ssrf_cap_ownership_and_edge_wns(client, auth):
    path = "/api/v1/push/subscription"

    # Unsafe endpoints rejected (HTTP, creds, custom port, IP literal, loopback, unknown host)
    for bad_ep in [
        "http://fcm.googleapis.com/send/1",
        "https://user:pass@fcm.googleapis.com/send/1",
        "https://fcm.googleapis.com:8443/send/1",
        "https://127.0.0.1/send/1",
        "https://169.254.169.254/latest/meta-data",
        "https://evil.example.com/push/1",
    ]:
        sub = _valid_sub()
        sub["endpoint"] = bad_ep
        assert client.put(path, json=sub, headers=auth).status_code == 422

    # Regional Microsoft Edge WNS host accepted
    edge_sub = _valid_sub("edge", host="wns2-pn1p.notify.windows.com")
    r_edge = client.put(path, json=edge_sub, headers=auth)
    assert r_edge.status_code == 200
    edge_id = r_edge.json()["id"]

    # Idempotent re-registration does not consume cap
    assert client.put(path, json=edge_sub, headers=auth).status_code == 200

    # Add 4 more (total 5 = default cap), then 6th fails with 409
    for i in range(4):
        assert client.put(path, json=_valid_sub(f"cap-{i}"), headers=auth).status_code == 200
    assert client.put(path, json=_valid_sub("cap-overflow"), headers=auth).status_code == 409

    # Create a second admin user and verify ownership protection
    now = utcnow()
    client.test_db.users.insert_one(
        {
            "name": "Second Admin",
            "email": "admin2@example.com",
            "role": "admin",
            "password_hash": password_hash.hash("second-password-123"),
            "created_at": now,
            "updated_at": now,
        }
    )
    auth2 = {
        "Authorization": "Bearer "
        + client.post(
            "/api/v1/auth/login",
            json={"email": "admin2@example.com", "password": "second-password-123"},
        ).json()["access_token"]
    }
    # Admin 2 cannot hijack Admin 1's endpoint or delete it
    assert client.put(path, json=edge_sub, headers=auth2).status_code == 409
    assert client.delete(f"{path}/{edge_id}", headers=auth2).status_code == 204
    assert client.test_db.subscriptions.find_one({"_id": edge_id}) is not None


def test_concurrent_subscription_cap_enforcement(client, auth):
    path = "/api/v1/push/subscription"
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda i: client.put(path, json=_valid_sub(f"conc-{i}"), headers=auth).status_code,
                range(8),
            )
        )
    assert results.count(200) == 5
    assert results.count(409) == 3


def test_durable_notification_crash_repair_expiry_and_concurrency(client, auth, upload, monkeypatch):
    # Register 2 subscriptions
    sub1 = client.put("/api/v1/push/subscription", json=_valid_sub("s1"), headers=auth).json()["id"]
    sub2 = client.put("/api/v1/push/subscription", json=_valid_sub("s2"), headers=auth).json()["id"]

    # Simulate crash before notification dispatch by stopping worker & patching enqueue temporarily
    monkeypatch.setattr(push_routes, "webpush", lambda **kw: None)
    ev = str(uuid4())
    ts = utcnow().isoformat()
    assert upload(event_id=ev, detected_at=ts).status_code == 201
    assert client.test_db.notification_jobs.count_documents({"event_id": ev}) == 2

    # Simulate crash window: delete notification_jobs as if backend crashed after alert insert
    client.test_db.notification_jobs.delete_many({"event_id": ev})
    assert client.test_db.notification_jobs.count_documents({"event_id": ev}) == 0

    # Idempotent retry repairs missing notification jobs without duplicating detection/alert
    assert upload(event_id=ev, detected_at=ts).status_code == 200
    assert client.test_db.detections.count_documents({"event_id": ev}) == 1
    assert client.test_db.alerts.count_documents({}) == 1
    assert client.test_db.notification_jobs.count_documents({"event_id": ev}) == 2

    # Concurrent claim test: only one worker claims a pending job
    ev2 = str(uuid4())
    client.test_db.notification_jobs.update_many(
        {}, {"$set": {"status": "completed"}}
    )
    client.test_db.detections.update_many({}, {"$set": {"created_at": utcnow() - timedelta(seconds=60)}})

    sent_payloads = []
    active_calls = {"cur": 0, "max": 0}
    lock = threading.Lock()

    def slow_push(**kw):
        with lock:
            active_calls["cur"] += 1
            active_calls["max"] = max(active_calls["max"], active_calls["cur"])
        time.sleep(0.05)
        sent_payloads.append(json.loads(kw["data"]))
        with lock:
            active_calls["cur"] -= 1

    monkeypatch.setattr(push_routes, "webpush", slow_push)
    assert upload(event_id=ev2, detected_at=(utcnow() - timedelta(seconds=120)).isoformat()).status_code == 201
    assert len(sent_payloads) == 2
    assert all(p["delayed"] is True and p["age_seconds"] >= 60 for p in sent_payloads)
    assert active_calls["max"] <= 5

    # Expired claim recovery + TTL expiry
    job_id = client.test_db.notification_jobs.find_one({"event_id": ev2})["_id"]
    client.test_db.notification_jobs.update_one(
        {"_id": job_id},
        {
            "$set": {
                "status": "claimed",
                "claimed_by": "crashed-worker",
                "claim_expires_at": utcnow() - timedelta(seconds=5),
                "expires_at": utcnow() - timedelta(seconds=1),
            }
        },
    )
    worker = NotificationWorker(client.app.state)
    client.portal.call(worker.drain_once)
    assert client.test_db.notification_jobs.find_one({"_id": job_id})["status"] == "expired"
    assert client.test_db.subscriptions.count_documents({}) == 2
    assert sub1 != sub2


def test_controlled_notification_experiment_outcomes(client, auth, upload, monkeypatch):
    """Task 13: Controlled experiment with restart, retries, 429, 410 cleanup, 401 VAPID, and duplicates."""
    s_ok = client.put("/api/v1/push/subscription", json=_valid_sub("ok"), headers=auth).json()["id"]
    s_429 = client.put("/api/v1/push/subscription", json=_valid_sub("429"), headers=auth).json()["id"]
    s_410 = client.put("/api/v1/push/subscription", json=_valid_sub("410"), headers=auth).json()["id"]
    s_401 = client.put("/api/v1/push/subscription", json=_valid_sub("401"), headers=auth).json()["id"]

    # Pause worker during initial upload to simulate backend restart before dispatch
    async def noop():
        return 0

    monkeypatch.setattr(client.app.state.notification_worker, "drain_once", noop)
    ev = str(uuid4())
    ts = utcnow().isoformat()
    assert upload(event_id=ev, detected_at=ts).status_code == 201
    # Duplicate submission does not create duplicate jobs
    assert upload(event_id=ev, detected_at=ts).status_code == 200
    assert client.test_db.notification_jobs.count_documents({"event_id": ev}) == 4

    # Restart backend app against same MongoDB and mock Push outcomes
    def mock_webpush(**kw):
        ep = kw["subscription_info"]["endpoint"]
        if ep.endswith("dev-429"):
            raise WebPushException("throttled", response=SimpleNamespace(status_code=429, headers={"Retry-After": "1"}))
        if ep.endswith("dev-410"):
            raise WebPushException("gone", response=SimpleNamespace(status_code=410, headers={}))
        if ep.endswith("dev-401"):
            raise WebPushException("bad vapid", response=SimpleNamespace(status_code=401, headers={}))
        return SimpleNamespace(status_code=201)

    monkeypatch.setattr(push_routes, "webpush", mock_webpush)
    restarted = create_app(client.app.state.config)
    with TestClient(restarted) as c2:
        c2.portal.call(c2.app.state.notification_worker.drain_once)

    jobs = {j["subscription_id"]: j for j in client.test_db.notification_jobs.find({"event_id": ev})}
    assert jobs[s_ok]["status"] == "completed"
    assert jobs[s_429]["status"] == "pending" and jobs[s_429]["last_status_code"] == 429
    assert jobs[s_410]["status"] == "rejected" and jobs[s_410]["last_status_code"] == 410
    assert jobs[s_401]["status"] == "pending" and jobs[s_401]["last_status_code"] == 401
    # 410 stale subscription removed, 401 VAPID error subscription preserved!
    assert client.test_db.subscriptions.find_one({"_id": s_410}) is None
    assert client.test_db.subscriptions.find_one({"_id": s_401}) is not None
    assert client.test_db.subscriptions.find_one({"_id": s_ok}) is not None


def test_login_rate_limiting_and_spoofed_proxy_headers(client):
    # 5 failed attempts -> 6th returns 429 with Retry-After, even with spoofed X-Forwarded-For or email casing
    for i in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "Admin@Example.com" if i % 2 else "admin@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": f"1.2.3.{i}"},
        )
        assert r.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "test-password-123"},
        headers={"X-Forwarded-For": "9.9.9.9"},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1

    # Limiter window expiry unit check
    lim = SlidingWindowLimiter(max_attempts=2, window_seconds=10)
    assert lim.hit("k", now=100)[0] is True
    assert lim.hit("k", now=101)[0] is True
    assert lim.hit("k", now=102)[0] is False
    assert lim.hit("k", now=111)[0] is True


def test_early_auth_and_upload_size_guard_asgi(client, auth):
    # 1. Unauthenticated upload rejected 401 before body parsing
    r_unauth = client.post("/api/v1/detector/detections", content=b"x" * 100)
    assert r_unauth.status_code == 401

    # 2. Oversized Content-Length rejected 413 early
    r_cl = client.post(
        "/api/v1/detector/detections",
        headers={"X-Detector-Key": DETECTOR_KEY, "Content-Length": str(10 * 1024 * 1024)},
        content=b"small",
    )
    assert r_cl.status_code == 413

    # 3. Streaming/chunked upload without Content-Length exceeding limit rejected 413
    from app.services.upload_guard import UploadGuardMiddleware

    async def dummy_downstream(scope, receive, send):
        while True:
            msg = await receive()
            if not msg.get("more_body"):
                break

    guard = UploadGuardMiddleware(dummy_downstream, client.app)

    async def send_chunked():
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "path": "/api/v1/detector/detections",
            "headers": [(b"x-detector-key", DETECTOR_KEY.encode())],
        }
        chunks = [b"a" * (1024 * 1024)] * 6
        idx = 0

        async def receive():
            nonlocal idx
            if idx < len(chunks):
                body = chunks[idx]
                idx += 1
                return {"type": "http.request", "body": body, "more_body": idx < len(chunks)}
            return {"type": "http.request", "body": b"", "more_body": False}

        sent = []

        async def send(msg):
            sent.append(msg)

        await guard(scope, receive, send)
        return sent

    messages = asyncio.run(send_chunked())
    assert messages[0]["status"] == 413

    # 4. Oversized decoded image dimensions (>16MP) rejected 415
    big_img = io.BytesIO()
    Image.new("RGB", (5000, 4000)).save(big_img, "PNG")  # 20 MP, small PNG bytes
    r_dim = client.post(
        "/api/v1/detector/detections",
        data={
            "event_id": str(uuid4()),
            "confidence": "0.8",
            "detected_at": utcnow().isoformat(),
            "camera_source": "cam0",
            "model_name": "elephant_v2",
        },
        files={"image": ("big.png", big_img.getvalue(), "image/png")},
        headers={"X-Detector-Key": DETECTOR_KEY},
    )
    assert r_dim.status_code == 415


def test_jwt_default_60m_signature_and_role_enforcement(client, auth):
    config = client.app.state.config
    assert config.access_token_expire_minutes == 60
    token = auth["Authorization"].split()[1]
    claims = jwt.decode(
        token,
        config.jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        audience="suchana-app",
        issuer="suchana",
    )
    assert 3500 <= (claims["exp"] - claims["iat"]) <= 3605

    # Invalid signature rejected
    bad_sig = jwt.encode(claims, "wrong-secret-" + "z" * 32, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_sig}"}).status_code == 401

    # Non-admin role rejected even with valid signature
    now = utcnow()
    uid = client.test_db.users.insert_one(
        {
            "name": "Viewer",
            "email": "viewer@example.com",
            "role": "viewer",
            "password_hash": password_hash.hash("viewer-password-123"),
            "created_at": now,
            "updated_at": now,
        }
    ).inserted_id
    viewer_tok = jwt.encode(
        {"sub": str(uid), "iat": now, "exp": now + timedelta(minutes=10), "iss": "suchana", "aud": "suchana-app"},
        config.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 401


def test_claim_next_job_concurrency(client):
    client.portal.call(client.app.state.notification_worker.stop)
    now = utcnow()
    jid = client.test_db.notification_jobs.insert_one(
        {
            "event_id": "e1",
            "subscription_id": "s1",
            "status": "pending",
            "next_attempt_at": now - timedelta(seconds=1),
            "created_at": now,
        }
    ).inserted_id

    async def race():
        return await asyncio.gather(
            claim_next_job(client.app.state.db, "w1", 30, now=now),
            claim_next_job(client.app.state.db, "w2", 30, now=now),
        )

    c1, c2 = client.portal.call(race)
    claimed = [c for c in (c1, c2) if c is not None]
    assert len(claimed) == 1 and claimed[0]["_id"] == jid


def test_autonomous_reconciliation_eventual_429_completion_and_jwt_migration(
    client, auth, upload, monkeypatch
):
    """Phase 6A audit: autonomous crash-window repair without detector retry, 429->completed, redirects blocked, and 1440m JWT compatibility."""
    s_id = client.put("/api/v1/push/subscription", json=_valid_sub("recon"), headers=auth).json()["id"]

    # 1. Simulate crash after alert insert before notification_enqueued=True (detector never retries)
    async def noop():
        return 0

    monkeypatch.setattr(client.app.state.notification_worker, "drain_once", noop)
    ev = str(uuid4())
    assert upload(event_id=ev, detected_at=utcnow().isoformat()).status_code == 201
    client.test_db.notification_jobs.delete_many({"event_id": ev})
    client.test_db.alerts.update_many({}, {"$unset": {"notification_enqueued": ""}})

    # 2. Restart worker: first attempt returns 429, second attempt succeeds (201) and verifies max_redirects=0
    attempts = {"count": 0, "max_redirects": None}

    def flaky_then_ok(**kw):
        attempts["count"] += 1
        attempts["max_redirects"] = kw["requests_session"].max_redirects
        if attempts["count"] == 1:
            raise WebPushException("throttled", response=SimpleNamespace(status_code=429, headers={"Retry-After": "1"}))
        return SimpleNamespace(status_code=201)

    monkeypatch.setattr(push_routes, "webpush", flaky_then_ok)
    restarted = create_app(client.app.state.config)
    with TestClient(restarted) as c2:
        c2.portal.call(c2.app.state.notification_worker.drain_once)
        job = client.test_db.notification_jobs.find_one({"event_id": ev, "subscription_id": s_id})
        assert job is not None and job["status"] == "pending" and job["last_status_code"] == 429
        assert attempts["max_redirects"] == 0

        # Advance next_attempt_at and drain again -> eventual completion
        client.test_db.notification_jobs.update_one(
            {"_id": job["_id"]}, {"$set": {"next_attempt_at": utcnow() - timedelta(seconds=1)}}
        )
        c2.portal.call(c2.app.state.notification_worker.drain_once)
        done = client.test_db.notification_jobs.find_one({"_id": job["_id"]})
        assert done["status"] == "completed" and done["attempts"] == 2

    # 3. Verify legacy 1440-minute JWT remains valid under 60-minute config
    cfg = client.app.state.config
    uid = client.test_db.users.find_one({"email": "admin@example.com"})["_id"]
    now = utcnow()
    legacy_token = jwt.encode(
        {"sub": str(uid), "iat": now, "exp": now + timedelta(minutes=1440), "iss": "suchana", "aud": "suchana-app"},
        cfg.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {legacy_token}"}).status_code == 200
