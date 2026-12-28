from datetime import timedelta
from uuid import uuid4

from app.utils.documents import utcnow


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "database": "connected"}
    assert client.get("/openapi.json").status_code == 200


def test_login_and_current_user(client, auth):
    response = client.get("/api/v1/auth/me", headers=auth)
    assert response.status_code == 200
    assert response.json()["email"] == "admin@example.com"
    assert "password_hash" not in response.json()


def test_login_failure(client):
    for email in ["admin@example.com", "unknown@example.com"]:
        response = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong"})
        assert response.status_code == 401
        assert response.json()["error"]["message"] == "Invalid email or password"


def test_unauthorized(client):
    for path in ["/detections", "/alerts", "/settings", "/dashboard/summary", "/auth/me"]:
        assert client.get("/api/v1" + path).status_code == 401
        assert (
            client.get("/api/v1" + path, headers={"Authorization": "Bearer invalid"}).status_code
            == 401
        )


def test_detector_key(client):
    body = {"monitoring_active": True, "model_name": "test"}
    assert client.post("/api/v1/detector/heartbeat", json=body).status_code == 401
    assert client.get("/api/v1/detector/settings").status_code == 401
    assert (
        client.post(
            "/api/v1/detector/heartbeat", json=body, headers={"X-Detector-Key": "wrong"}
        ).status_code
        == 401
    )


def test_detection_lifecycle(client, auth, upload):
    response = upload()
    assert response.status_code == 201, response.text
    detection = response.json()
    assert detection["detected_class"] == "elephant"
    assert detection["detected_at"].endswith(("Z", "+00:00"))
    listing = client.get("/api/v1/detections", headers=auth).json()
    assert listing["total"] == 1
    detail = client.get("/api/v1/detections/" + detection["id"], headers=auth).json()
    assert detail["alert"]["status"] == "unread"
    assert client.get(detection["image_url"]).status_code == 401
    assert client.get(detection["image_url"], headers=auth).headers["content-type"] == "image/jpeg"
    alerts = client.get("/api/v1/alerts/unread", headers=auth).json()
    assert alerts["items"][0]["detection"]["confidence"] == 0.87
    aid = alerts["items"][0]["id"]
    ack = client.patch(f"/api/v1/alerts/{aid}/acknowledge", headers=auth).json()
    assert ack["status"] == "acknowledged"
    assert ack["acknowledged_by"] is not None
    assert client.patch(f"/api/v1/alerts/{aid}/acknowledge", headers=auth).json() == ack
    summary = client.get("/api/v1/dashboard/summary", headers=auth).json()
    assert summary["total_detections"] == summary["detections_today"] == 1
    assert summary["total_alerts"] == 1 and summary["unread_alerts"] == 0
    assert client.delete("/api/v1/detections/" + detection["id"], headers=auth).status_code == 204
    assert client.get(detection["image_url"], headers=auth).status_code == 404
    assert client.get("/api/v1/alerts", headers=auth).json()["total"] == 0


def test_cooldown_and_idempotency(client, auth, upload):
    event_id = str(uuid4())
    original_time = utcnow().isoformat()
    first = upload(event_id=event_id, detected_at=original_time)
    retry = upload(event_id=event_id, detected_at=original_time)
    assert first.status_code == 201 and retry.status_code == 200
    assert first.json()["id"] == retry.json()["id"]
    assert upload().status_code == 429
    assert client.get("/api/v1/alerts", headers=auth).json()["total"] == 1
    client.test_db.detections.update_many(
        {}, {"$set": {"created_at": utcnow() - timedelta(seconds=31)}}
    )
    assert upload().status_code == 201


def test_invalid_detection(client, auth, upload):
    # Preserve rejection coverage for an explicitly saved 0.60 threshold.
    client.test_db.settings.update_one({}, {"$set": {"confidence_threshold": 0.60}})
    for fields in [
        {"confidence": "0.5"},
        {"confidence": "nan"},
        {"detected_at": "2026-01-01T00:00:00"},
        {"detected_at": (utcnow() + timedelta(days=1)).isoformat()},
        {"event_id": "invalid"},
    ]:
        assert upload(**fields).status_code == 422
    assert client.get("/api/v1/detections", headers=auth).json()["total"] == 0


def test_bad_image(client):
    response = client.post(
        "/api/v1/detector/detections",
        data={
            "event_id": str(uuid4()),
            "confidence": ".9",
            "detected_at": utcnow().isoformat(),
            "camera_source": "test",
            "model_name": "test",
        },
        files={"image": ("../../bad.jpg", b"not an image", "image/jpeg")},
        headers={"X-Detector-Key": "test-detector-" + "b" * 40},
    )
    assert response.status_code == 415


def test_settings_and_status(client, auth):
    for settings in [
        {"confidence_threshold": 0.01, "alert_cooldown_seconds": 30},
        {"confidence_threshold": 0.6, "alert_cooldown_seconds": 0},
    ]:
        assert client.patch("/api/v1/settings", json=settings, headers=auth).status_code == 422
    assert (
        client.patch(
            "/api/v1/settings",
            json={"confidence_threshold": 0.75, "alert_cooldown_seconds": 60},
            headers=auth,
        ).status_code
        == 200
    )
    key = {"X-Detector-Key": "test-detector-" + "b" * 40}
    assert (
        client.get("/api/v1/detector/settings", headers=key).json()["confidence_threshold"] == 0.75
    )
    assert not client.get("/api/v1/system/status", headers=auth).json()["detector_online"]
    for active in [True, False]:
        assert (
            client.post(
                "/api/v1/detector/heartbeat",
                headers=key,
                json={"monitoring_active": active, "model_name": "test"},
            ).status_code
            == 200
        )
        assert (
            client.get("/api/v1/system/status", headers=auth).json()["monitoring_active"] == active
        )
    assert client.test_db.system.count_documents({}) == 1
    client.test_db.system.update_one(
        {}, {"$set": {"last_heartbeat": utcnow() - timedelta(seconds=46)}}
    )
    assert not client.get("/api/v1/system/status", headers=auth).json()["detector_online"]


def test_ids_pagination_missing_media(client, auth):
    assert client.get("/api/v1/detections/not-an-id", headers=auth).status_code == 422
    assert client.get("/api/v1/detections/" + "a" * 24, headers=auth).status_code == 404
    assert client.get("/api/v1/detections?page=0", headers=auth).status_code == 422
    assert client.get("/api/v1/alerts?page_size=101", headers=auth).status_code == 422
    assert client.get("/api/v1/media/unsafe.jpg", headers=auth).status_code == 404


def test_websocket_broadcast(client, auth, upload):
    with client.websocket_connect("/ws/alerts") as websocket:
        websocket.send_json({"type": "authenticate", "token": auth["Authorization"].split()[1]})
        assert websocket.receive_json()["type"] == "connected"
        response = upload()
        assert response.status_code == 201
        event = websocket.receive_json()
        assert event["type"] == "elephant_alert"
        assert event["data"]["detection_id"] == response.json()["id"]
        websocket.send_json({"type": "ping"})
        assert websocket.receive_json()["type"] == "pong"


def test_websocket_rejects_invalid_token(client):
    from starlette.websockets import WebSocketDisconnect

    with client.websocket_connect("/ws/alerts") as websocket:
        websocket.send_json({"type": "authenticate", "token": "invalid"})
        try:
            websocket.receive_json()
            raise AssertionError("Invalid socket was accepted")
        except WebSocketDisconnect as exc:
            assert exc.code == 4401


def test_prototype_threshold_default(client, upload):
    assert client.test_db.settings.find_one({})['confidence_threshold'] == 0.35
    assert upload(confidence='0.34').status_code == 422
    assert upload(confidence='0.40').status_code == 201
