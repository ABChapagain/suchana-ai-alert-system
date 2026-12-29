"""Deterministic Phase 4 backend policy, heartbeat, audit, migration, and integration tests."""

from datetime import timedelta
from types import SimpleNamespace

import httpx
from app.main import create_app
from app.utils.documents import utcnow
from fastapi.testclient import TestClient

from detector import detector as detector_app
from detector.config import DetectorConfig
from detector.models import HASHES
from detector.worker import NetworkWorker

DETECTOR_HEADERS = {"X-Detector-Key": "test-detector-" + "b" * 40}


def test_stale_heartbeat_and_detector_states(client, auth):
    # Initially offline
    st0 = client.get("/api/v1/system/status", headers=auth).json()
    assert not st0["detector_online"] and st0["detector_state"] == "offline"
    assert st0["heartbeat_timeout_seconds"] == 15

    # Active, paused, degraded, error states
    for state, active in [("active", True), ("paused", False), ("degraded", True), ("error", False)]:
        res = client.post(
            "/api/v1/detector/heartbeat",
            headers=DETECTOR_HEADERS,
            json={
                "detector_id": "det-cam-1",
                "monitoring_active": active,
                "state": state,
                "model_name": "elephant_v2",
                "model_profile": "elephant_v2",
                "camera_source": "rtsp://10.0.0.10:554/live",
                "source_type": "rtsp",
                "detection_enabled": active,
                "camera_healthy": state in ("active", "degraded"),
                "inference_ready": state != "error",
                "backend_connected": state != "degraded",
                "queue_healthy": state != "error",
                "settings_source": "online" if state != "degraded" else "cached",
                "pending_events": 3 if state == "degraded" else 0,
                "rejected_events": 1 if state == "degraded" else 0,
                "oldest_pending_age_seconds": 12.5 if state == "degraded" else 0.0,
                "last_error": "Model error" if state == "error" else None,
            },
        )
        assert res.status_code == 200
        st = client.get("/api/v1/system/status", headers=auth).json()
        assert st["detector_online"] is True
        assert st["detector_state"] == state
        assert st["monitoring_active"] is active
        assert st["detector_id"] == "det-cam-1"

    # Stale heartbeat (>15s) becomes offline even if monitoring_active was True
    client.post(
        "/api/v1/detector/heartbeat",
        headers=DETECTOR_HEADERS,
        json={"monitoring_active": True, "state": "active", "model_name": "elephant_v2"},
    )
    client.test_db.system.update_one(
        {"_id": "detector"},
        {"$set": {"last_heartbeat": utcnow() - timedelta(seconds=16)}},
    )
    stale = client.get("/api/v1/system/status", headers=auth).json()
    assert not stale["detector_online"]
    assert stale["detector_state"] == "offline"
    assert not stale["monitoring_active"]

    # Graceful shutdown marks offline immediately
    client.post(
        "/api/v1/detector/heartbeat",
        headers=DETECTOR_HEADERS,
        json={
            "monitoring_active": False,
            "state": "paused",
            "model_name": "elephant_v2",
            "shutting_down": True,
        },
    )
    shut = client.get("/api/v1/system/status", headers=auth).json()
    assert not shut["detector_online"] and shut["detector_state"] == "offline"


def test_timed_pause_validation_auth_expiry_audit_and_restart(client, auth, upload):
    # Unauthorized attempts
    assert client.post("/api/v1/camera/pause", json={"duration_minutes": 10, "reason": "test"}).status_code == 401
    assert client.post("/api/v1/camera/pause", json={"duration_minutes": 10, "reason": "test"}, headers=DETECTOR_HEADERS).status_code == 401
    assert client.post("/api/v1/camera/resume", headers=DETECTOR_HEADERS).status_code == 401
    assert client.post("/api/v1/camera/maintenance", json={"locked": True, "reason": "maint"}, headers=DETECTOR_HEADERS).status_code == 401

    # Validation: missing/blank reason, invalid duration
    for bad in [
        {"duration_minutes": 15},
        {"duration_minutes": 15, "reason": "   "},
        {"duration_minutes": 0, "reason": "valid"},
        {"duration_minutes": 61, "reason": "valid"},
    ]:
        assert client.post("/api/v1/camera/pause", json=bad, headers=auth).status_code == 422

    # Create timed pause
    p1 = client.post(
        "/api/v1/camera/pause",
        json={"duration_minutes": 15, "reason": "Routine camera cleaning"},
        headers=auth,
    )
    assert p1.status_code == 200
    body1 = p1.json()
    assert body1["camera_enabled"] is False
    assert body1["pause_active"] is True
    assert body1["pause_reason"] == "Routine camera cleaning"
    assert body1["paused_by"] == "Test Admin"
    assert upload().status_code == 409

    # Extend pause
    p2 = client.post(
        "/api/v1/camera/pause",
        json={"duration_minutes": 30, "reason": "Still cleaning lens"},
        headers=auth,
    )
    assert p2.status_code == 200 and p2.json()["pause_reason"] == "Still cleaning lens"

    # Persistence across backend app restart
    restarted_app = create_app(client.app.state.config)
    with TestClient(restarted_app) as c2:
        st_restart = c2.get("/api/v1/system/status", headers=auth).json()
        assert st_restart["camera_enabled"] is False
        assert st_restart["pause_active"] is True
        assert st_restart["pause_reason"] == "Still cleaning lens"

    # Manual early resume
    resumed = client.post("/api/v1/camera/resume", json={"reason": "Cleaning done"}, headers=auth)
    assert resumed.status_code == 200 and resumed.json()["camera_enabled"] is True

    # Automatic server-side expiry
    client.post(
        "/api/v1/camera/pause",
        json={"duration_minutes": 5, "reason": "Short test pause"},
        headers=auth,
    )
    client.test_db.settings.update_one(
        {"_id": "global"},
        {"$set": {"pause_until": utcnow() - timedelta(seconds=1)}},
    )
    st_expired = client.get("/api/v1/system/status", headers=auth).json()
    assert st_expired["camera_enabled"] is True
    assert st_expired["pause_active"] is False

    audit = client.get("/api/v1/camera/audit", headers=auth).json()["items"]
    actions = [item["action"] for item in audit]
    assert "pause" in actions
    assert "extend_pause" in actions
    assert "resume" in actions
    assert "auto_resume" in actions


def test_maintenance_lock_and_legacy_disabled_migration(client, auth):
    # Simulate legacy indefinite disable (camera_enabled=False, no pause_until, no maintenance_lock)
    client.test_db.settings.update_one(
        {"_id": "global"},
        {"$set": {"camera_enabled": False}, "$unset": {"maintenance_lock": "", "pause_until": ""}},
    )
    st = client.get("/api/v1/system/status", headers=auth).json()
    # Must NOT silently convert to enabled!
    assert st["camera_enabled"] is False
    assert st["maintenance_lock"] is True

    # Normal resume without unlock_maintenance fails 409
    assert client.post("/api/v1/camera/resume", headers=auth).status_code == 409

    # Explicit unlock succeeds
    unlock = client.post("/api/v1/camera/resume", json={"unlock_maintenance": True, "reason": "Verified"}, headers=auth)
    assert unlock.status_code == 200 and unlock.json()["camera_enabled"] is True


def test_controlled_integration_experiments(client, auth, tmp_path, monkeypatch):
    """Experiments A-E: lifecycle, heartbeat, timed pause expiry, offline freshness, and video mode."""
    from detector import api_client as api_mod

    # Route detector httpx calls directly to FastAPI TestClient
    class BridgeClient:
        def __init__(self, config):
            self.headers = {"X-Detector-Key": config.detector_api_key.get_secret_value()}

        def get(self, url):
            return client.get(url, headers=self.headers)

        def post(self, url, **kw):
            return client.post(url, headers=self.headers, **kw)

        def close(self):
            pass

    cfg = DetectorConfig(
        _env_file=None,
        detector_api_key="test-detector-" + "b" * 40,
        queue_path=tmp_path / "events.sqlite3",
        settings_cache_path=tmp_path / "settings.json",
        settings_max_age_seconds=1800,
        show_preview=False,
    )

    # Experiment D: Offline settings freshness, expiry, and reconciliation
    worker = NetworkWorker(cfg, "elephant_v2")
    worker.state.update(inference_ready=True)
    assert not worker.authorized  # Offline startup with no cache stays paused
    raw_bridge = BridgeClient(cfg)
    bridge = api_mod.ApiClient(cfg, client=raw_bridge)
    worker.poll_settings(bridge)
    assert worker.authorized is True and worker.state.authority_source == "online"

    # Simulate backend outage -> still authorized within 30m freshness
    class OfflineClient:
        def settings_document(self):
            raise httpx.ConnectError("offline")

    worker.poll_settings(OfflineClient())
    assert worker.authorized is True and worker.state.authority_source == "cached"

    # Simulate cached authorization expiry (>30m)
    worker.cache.value["retrieved_at"] -= 1900
    assert worker.authorized is False and worker.state.authority_source == "expired"
    assert worker.state.compute_state() == "paused"

    # Restore connectivity -> reconciles back to online
    worker.poll_settings(bridge)
    assert worker.authorized is True and worker.state.authority_source == "online"

    # Experiment C: Timed pause -> backend state + detector pause -> expiry -> auto-resume
    client.post(
        "/api/v1/camera/pause",
        json={"duration_minutes": 1, "reason": "Experiment C timed pause"},
        headers=auth,
    )
    worker.poll_settings(bridge)
    assert worker.authorized is False

    # Expire pause server-side and verify automatic resume + audit
    client.test_db.settings.update_one(
        {"_id": "global"},
        {"$set": {"pause_until": utcnow() - timedelta(seconds=1)}},
    )
    worker.poll_settings(bridge)
    assert worker.authorized is True
    audit_actions = [a["action"] for a in client.get("/api/v1/camera/audit", headers=auth).json()["items"]]
    assert "pause" in audit_actions and "auto_resume" in audit_actions

    # Experiment B: Heartbeat active -> stale offline -> recovery
    worker.state.update(inference_ready=True, camera_healthy=True, backend_connected=True)
    bridge.heartbeat(worker.state.heartbeat_payload())
    assert client.get("/api/v1/system/status", headers=auth).json()["detector_state"] == "active"
    client.test_db.system.update_one(
        {"_id": "detector"},
        {"$set": {"last_heartbeat": utcnow() - timedelta(seconds=20)}},
    )
    assert client.get("/api/v1/system/status", headers=auth).json()["detector_state"] == "offline"
    bridge.heartbeat(worker.state.heartbeat_payload())
    assert client.get("/api/v1/system/status", headers=auth).json()["detector_state"] == "active"

    # Experiment E: Recorded video synthetic fixture (no external notifications by default)
    vid = tmp_path / "synthetic.mp4"
    vid.write_bytes(b"synthetic")
    vcfg = DetectorConfig(
        _env_file=None,
        detector_api_key="test-detector-" + "b" * 40,
        source_type="video",
        video_path=str(vid),
        video_realtime=False,
        video_loop=False,
        allow_video_alerts=False,
        show_preview=False,
        queue_path=tmp_path / "vq.sqlite3",
        settings_cache_path=tmp_path / "vs.json",
        observation_interval_seconds=0.5,
        confirmation_hits=3,
        confirmation_window=5,
        confirmation_max_age_seconds=5,
    )

    class FakeVideoCap:
        def __init__(self):
            self.i = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return 2.0 if prop == 5 else self.i * 500.0

        def read(self):
            if self.i >= 4:
                return False, None
            self.i += 1
            return True, SimpleNamespace(
                shape=(32, 32, 3),
                tobytes=lambda idx=self.i: f"vf-{idx}".encode(),
                copy=lambda: SimpleNamespace(shape=(32, 32, 3)),
            )

        def release(self):
            pass

    box = SimpleNamespace(conf=[0.9], cls=[0], xyxy=[SimpleNamespace(tolist=lambda: [1, 1, 10, 10])])
    cv = SimpleNamespace(
        VideoCapture=lambda _: FakeVideoCap(),
        CAP_PROP_FPS=5,
        CAP_PROP_POS_MSEC=0,
        rectangle=lambda *a: None,
        putText=lambda *a: None,
        FONT_HERSHEY_SIMPLEX=0,
        imencode=lambda *a: (True, SimpleNamespace(tobytes=lambda: b"jpg")),
    )
    submitted = []

    class VideoWorker:
        def __init__(self, config, model_name):
            self.state = worker.state
            self.authorized = True
            self.settings = (0.35, 30)
            self.active = False
            self.last_frame = 0.0
            self.cache = None

        def start(self):
            pass

        def is_alive(self):
            return False

        def submit(self, *a):
            submitted.append(a)
            return True

    detector_app.run_detector(
        vcfg,
        model_loader=lambda _: (SimpleNamespace(predict=lambda *a, **kw: [SimpleNamespace(boxes=[box])]), [0], HASHES["elephant_v2"]),
        worker_factory=VideoWorker,
        preview_factory=lambda _: SimpleNamespace(latest=None, done=SimpleNamespace(set=lambda: None), start=lambda: None, cache=None),
        cv_module=cv,
    )
    # Recorded video completed at EOF without looping and suppressed external alerts by default
    assert submitted == []
    assert client.get("/api/v1/detections", headers=auth).json()["total"] == 0
