from unittest.mock import Mock
from uuid import uuid4

from app.routes import push


def test_push(client, auth, upload, monkeypatch):
    send = Mock()
    monkeypatch.setattr(push, "webpush", send)
    path = "/api/v1/push/subscription"
    assert client.get("/api/v1/push/key").status_code == 401
    assert len(client.get("/api/v1/push/key", headers=auth).json()["key"]) == 87
    sub = {"endpoint": "https://localhost/test", "keys": {"auth": "a" * 22, "p256dh": "b" * 87}}
    assert client.put(path, json=sub, headers=auth).status_code == 422
    sub["endpoint"] = "https://fcm.googleapis.com/fcm/send/test"
    identifier = client.put(path, json=sub, headers=auth).json()["id"]
    event = str(uuid4())
    from app.utils.documents import utcnow
    timestamp = utcnow().isoformat()
    assert upload(event_id=event, detected_at=timestamp).status_code == 201
    assert upload(event_id=event, detected_at=timestamp).status_code == 200
    send.assert_called_once()
    assert client.delete(path + "/" + identifier, headers=auth).status_code == 204
    assert upload(camera_source="other").status_code == 201
    send.assert_called_once()
