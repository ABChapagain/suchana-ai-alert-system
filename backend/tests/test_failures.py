from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import AsyncMock

import jwt
from app.utils.documents import utcnow
from pymongo.errors import ServerSelectionTimeoutError


def test_expired_token_is_rejected(client, auth):
    config = client.app.state.config
    token = auth["Authorization"].split()[1]
    claims = jwt.decode(
        token,
        config.jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        audience="suchana-app",
        issuer="suchana",
    )
    claims["exp"] = utcnow() - timedelta(seconds=1)
    expired = jwt.encode(claims, config.jwt_secret.get_secret_value(), algorithm="HS256")
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )


def test_database_outage_returns_structured_503(client, monkeypatch):
    monkeypatch.setattr(
        client.app.state.db,
        "command",
        AsyncMock(side_effect=ServerSelectionTimeoutError("test outage")),
    )
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["message"] == "Database unavailable; retry shortly"


def test_failed_alert_write_compensates_detection_and_image(client, upload, monkeypatch):
    alerts = client.app.state.db.alerts
    monkeypatch.setattr(
        alerts, "insert_one", AsyncMock(side_effect=ServerSelectionTimeoutError("test failure"))
    )
    monkeypatch.setattr(client.app.state.db, "alerts", alerts, raising=False)
    response = upload()
    assert response.status_code == 503
    assert client.test_db.detections.count_documents({}) == 0
    assert client.test_db.alerts.count_documents({}) == 0
    assert list(client.app.state.config.upload_dir.glob("*.jpg")) == []


def test_concurrent_events_enforce_cooldown(client, upload):
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: upload(), range(2)))
    assert sorted(response.status_code for response in responses) == [201, 429]
    assert client.test_db.detections.count_documents({}) == 1
    assert client.test_db.alerts.count_documents({}) == 1
