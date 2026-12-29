import io
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from app.main import create_app
from PIL import Image


def test_web_root(client):
    assert "Suchana" in client.get("/").text
    assert client.get("/app.js").status_code == 200
    assert client.get("/.env").status_code == 404


def test_browser(client, upload):
    script = Path(__file__).parents[2] / "scripts/check.cjs"
    if not (script.parent.parent / ".tools/webtest/node_modules/playwright").exists():
        pytest.skip("Optional Chrome test requires local Playwright setup")
    server = uvicorn.Server(
        uvicorn.Config(create_app(client.app.state.config), host="127.0.0.1", port=18191)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        with subprocess.Popen(
            ["node", str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        ) as process:
            assert process.stdout.readline().strip() == "connected"
            with httpx.Client(base_url="http://127.0.0.1:18191") as http:
                image = io.BytesIO()
                Image.new("RGB", (32, 32)).save(image, "JPEG")
                for _ in range(30):
                    response = http.post(
                        "/api/v1/detector/preview",
                        content=image.getvalue(),
                        headers={"X-Detector-Key": "test-detector-" + "b" * 40},
                    )
                    if response.json()["active"]:
                        break
                    time.sleep(0.1)
                assert response.json()["active"]
                response = upload(
                    target=http,
                    elephants='[{"x":1,"y":1,"width":12,"height":20,"confidence":0.87},{"x":18,"y":4,"width":10,"height":15,"confidence":0.73}]',
                )
                assert response.status_code == 201
                assert response.json()["elephant_count"] == 2
            process.communicate("go\n", timeout=40)
            assert process.returncode == 0
    finally:
        server.should_exit = True
        thread.join(5)


def test_preview_access_and_expiry(client, auth):
    path = "/api/v1/camera/frame"
    post = "/api/v1/detector/preview"
    key = {"X-Detector-Key": "test-detector-" + "b" * 40}
    assert client.get(path, headers=key).status_code == 401
    assert client.post(post, headers=auth).status_code == 401
    assert not client.post(post, headers=key).json()["active"]
    assert client.get(path, headers=auth).status_code == 204
    assert client.post(post, headers=key, content=b"bad").status_code == 415
    client.app.state.preview = (time.monotonic() - 3, b"old")
    assert client.get(path, headers=auth).status_code == 204


def test_camera_switch(client, auth, upload):
    path = "/api/v1/camera"
    key = {"X-Detector-Key": "test-detector-" + "b" * 40}
    assert client.patch(path, json={"enabled": False, "reason": "test"}, headers=key).status_code == 401
    assert client.patch(path, json={"enabled": False}, headers=auth).status_code == 422
    for enabled in [False, True]:
        payload = {"enabled": enabled} if enabled else {"enabled": False, "reason": "Switch test", "duration_minutes": 10}
        assert client.patch(path, json=payload, headers=auth).status_code == 200
        assert client.test_db.settings.find_one()["camera_enabled"] is enabled
        client.get(path + "/frame", headers=auth)
        state = client.post("/api/v1/detector/preview", headers=key).json()
        assert state["camera_enabled"] is enabled
        assert state["active"] is enabled
        assert upload().status_code == (201 if enabled else 409)
