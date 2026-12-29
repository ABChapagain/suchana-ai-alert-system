import io
import os
import shutil
import socket
import subprocess
import time
from uuid import uuid4

import pytest
from app.auth.security import password_hash
from app.config import Settings
from app.main import create_app
from app.utils.documents import utcnow
from fastapi.testclient import TestClient
from PIL import Image
from pymongo import MongoClient


@pytest.fixture(scope="session")
def mongo_uri(tmp_path_factory):
    external_uri = os.environ.get("SUCHANA_TEST_MONGO_URI")
    if external_uri:
        client = MongoClient(external_uri, serverSelectionTimeoutMS=3000)
        try:
            client.admin.command("ping")
            yield external_uri
        finally:
            client.close()
        return

    executable = shutil.which("mongod")
    if not executable:
        pytest.skip("MongoDB integration tests require mongod on PATH; never use a production URI")
    directory = tmp_path_factory.mktemp("suchana-mongo")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(
        [
            executable,
            "--dbpath",
            str(directory),
            "--port",
            str(port),
            "--bind_ip",
            "127.0.0.1",
            "--logpath",
            str(directory / "mongo.log"),
            "--quiet",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    uri = f"mongodb://127.0.0.1:{port}"
    client = MongoClient(uri, serverSelectionTimeoutMS=200)
    try:
        for _ in range(100):
            try:
                client.admin.command("ping")
                break
            except Exception:
                if process.poll() is not None:
                    pytest.fail(f"Isolated mongod failed to start; see {directory / 'mongo.log'}")
                time.sleep(0.1)
        else:
            pytest.fail("Isolated mongod startup timed out")
        yield uri
    finally:
        client.close()
        process.terminate()
        process.wait(timeout=20)


@pytest.fixture
def client(mongo_uri, tmp_path):
    name = "suchana_test_" + uuid4().hex
    config = Settings(
        _env_file=None,
        environment="test",
        mongodb_uri=mongo_uri,
        mongodb_database=name,
        jwt_secret="test-jwt-" + "a" * 40,
        detector_api_key="test-detector-" + "b" * 40,
        upload_dir=tmp_path / "uploads",
    )
    sync = MongoClient(mongo_uri, tz_aware=True)
    now = utcnow()
    sync[name].users.insert_one(
        {
            "name": "Test Admin",
            "email": "admin@example.com",
            "role": "admin",
            "password_hash": password_hash.hash("test-password-123"),
            "created_at": now,
            "updated_at": now,
        }
    )
    app = create_app(config)
    with TestClient(app) as test_client:
        test_client.test_db = sync[name]
        yield test_client
    sync.drop_database(name)
    sync.close()


@pytest.fixture
def auth(client):
    response = client.post(
        "/api/v1/auth/login", json={"email": "admin@example.com", "password": "test-password-123"}
    )
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def upload(client):
    def send(target=client, **overrides):
        output = io.BytesIO()
        Image.new("RGB", (32, 32), "green").save(output, "JPEG")
        data = {
            "event_id": str(uuid4()),
            "confidence": "0.87",
            "detected_at": utcnow().isoformat(),
            "camera_source": "test-camera",
            "model_name": "test-model-no-inference",
        }
        data.update(overrides)
        return target.post(
            "/api/v1/detector/detections",
            data=data,
            files={"image": ("capture.jpg", output.getvalue(), "image/jpeg")},
            headers={"X-Detector-Key": "test-detector-" + "b" * 40},
        )

    return send
