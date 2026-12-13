import subprocess
import threading
from pathlib import Path

import httpx
import pytest
import uvicorn
from app.main import create_app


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
                assert upload(target=http).status_code == 201
            process.communicate("go\n", timeout=40)
            assert process.returncode == 0
    finally:
        server.should_exit = True
        thread.join(5)
