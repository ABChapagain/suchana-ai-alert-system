"""Disposable backend for Android integration tests. Never uses backend/.env or existing MongoDB."""
import base64
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

from app.auth.security import password_hash  # noqa: E402
from app.utils.documents import utcnow  # noqa: E402


def main():
    directory = ROOT / '.tools/e2e'
    directory.mkdir(parents=True, exist_ok=True)
    mongo_dir = directory / ('mongo-' + secrets.token_hex(4))
    mongo_dir.mkdir()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    mongo = subprocess.Popen(['mongod', '--dbpath', str(mongo_dir), '--port', str(port),
        '--bind_ip', '127.0.0.1', '--logpath', str(mongo_dir / 'mongo.log')],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = MongoClient(f'mongodb://127.0.0.1:{port}', serverSelectionTimeoutMS=300)
    backend = None
    try:
        for _ in range(100):
            try:
                client.admin.command('ping')
                break
            except Exception:
                time.sleep(.1)
        else:
            raise RuntimeError('Disposable MongoDB did not start')
        key, password = secrets.token_urlsafe(48), secrets.token_urlsafe(24)
        now = utcnow()
        client.suchana_e2e.users.insert_one({'name': 'Integration Admin', 'email': 'e2e@example.com',
            'role': 'admin', 'password_hash': password_hash.hash(password),
            'created_at': now, 'updated_at': now})
        image = io.BytesIO()
        Image.new('RGB', (64, 64), 'green').save(image, 'JPEG')
        defines = directory / 'defines.json'
        defines.write_text(json.dumps({'API_BASE_URL': 'http://10.0.2.2:8011',
            'E2E_EMAIL': 'e2e@example.com', 'E2E_PASSWORD': password, 'E2E_DETECTOR_KEY': key,
            'E2E_IMAGE': base64.b64encode(image.getvalue()).decode()}))
        defines.chmod(0o600)
        env = {**os.environ, 'ENVIRONMENT': 'test', 'MONGODB_URI': f'mongodb://127.0.0.1:{port}',
               'MONGODB_DATABASE': 'suchana_e2e', 'JWT_SECRET': secrets.token_urlsafe(48),
               'DETECTOR_API_KEY': key, 'UPLOAD_DIR': str(directory / 'uploads')}
        backend = subprocess.Popen([str(ROOT / 'backend/.venv/bin/python'), '-m', 'uvicorn',
            'app.main:app', '--host', '0.0.0.0', '--port', '8011'], cwd=ROOT / 'backend', env=env)
        print('Disposable backend: port 8011. Test defines: .tools/e2e/defines.json. Ctrl+C stops it.', flush=True)
        backend.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if backend and backend.poll() is None:
            backend.terminate()
            backend.wait(timeout=15)
        client.close()
        mongo.terminate()
        mongo.wait(timeout=20)
        shutil.rmtree(mongo_dir)


if __name__ == '__main__':
    main()
