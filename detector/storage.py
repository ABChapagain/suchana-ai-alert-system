"""Durable local acceptance boundary. No credentials; JPEG is transactional SQLite BLOB."""
import hashlib
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path


class Outbox:
    def __init__(self, path, max_events=1000, max_bytes=256 * 1024 * 1024):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_events, self.max_bytes = max_events, max_bytes
        self.lock = threading.RLock()
        self.last = {}
        self.last_wall = {}
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY, metadata TEXT NOT NULL, jpeg BLOB,
                status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                retry_at REAL NOT NULL DEFAULT 0, error TEXT, accepted REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS cooldown (camera TEXT PRIMARY KEY, accepted REAL NOT NULL);''')
            if 'evidence_sha256' not in {r[1] for r in db.execute('PRAGMA table_info(events)')}:
                db.execute('ALTER TABLE events ADD COLUMN evidence_sha256 TEXT')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=3)
        try:
            db.execute('PRAGMA synchronous=FULL')
            db.execute(f'PRAGMA max_page_count={max(64, self.max_bytes // 4096 + 64)}')
            with db:
                yield db
        finally:
            db.close()

    def accept(self, metadata, jpeg, cooldown, now=None, wall=None):
        now = time.monotonic() if now is None else now
        wall = time.time() if wall is None else wall
        allowed = {'event_id', 'confidence', 'elephants', 'detected_at', 'camera_source', 'model_name'}
        if set(metadata) - allowed:
            raise ValueError('Unexpected metadata: credentials must never be queued')
        payload = json.dumps(metadata, sort_keys=True)
        camera = metadata['camera_source']
        with self.lock, self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT metadata,evidence_sha256 FROM events WHERE id=?', (metadata['event_id'],)).fetchone()
            if old:
                if old[0] != payload or (old[1] and old[1] != hashlib.sha256(jpeg).hexdigest()):
                    raise ValueError('Conflicting UUID')
                return False
            persisted = db.execute('SELECT accepted FROM cooldown WHERE camera=?', (camera,)).fetchone()
            elapsed = now - self.last[camera] if camera in self.last and persisted and self.last_wall[camera] == persisted[0] else max(0, wall - persisted[0]) if persisted else float('inf')
            if elapsed < cooldown:
                return False
            count, size = db.execute("SELECT count(*),coalesce(sum(length(jpeg)+length(metadata)),0) FROM events WHERE status!='delivered'").fetchone()
            if count >= self.max_events or size + len(jpeg) + len(payload) > self.max_bytes:
                raise OSError('Durable queue saturated; event NOT accepted; restore capacity')
            db.execute('INSERT INTO events(id,metadata,jpeg,status,accepted,evidence_sha256) VALUES(?,?,?,?,?,?)', (metadata['event_id'], payload, jpeg, 'pending', wall, hashlib.sha256(jpeg).hexdigest()))
            db.execute('INSERT OR REPLACE INTO cooldown VALUES(?,?)', (camera, wall))
            db.commit()  # Never consume in-process cooldown until durable commit succeeds.
            self.last[camera] = now
            self.last_wall[camera] = wall
            return True

    def due(self, now=None):
        with self.lock, self.db() as db:
            row = db.execute("SELECT id,metadata,jpeg,attempts FROM events WHERE status='pending' AND retry_at<=? ORDER BY accepted LIMIT 1", (time.time() if now is None else now,)).fetchone()
            return (row[0], json.loads(row[1]), row[2], row[3]) if row else None

    def outcome(self, identifier, status, error=None, retry_at=0):
        with self.lock, self.db() as db:
            db.execute('UPDATE events SET status=?,error=?,retry_at=?,attempts=attempts+1,jpeg=CASE WHEN ?=\'delivered\' THEN NULL ELSE jpeg END WHERE id=?', (status, error, retry_at, status, identifier))
            db.execute("DELETE FROM events WHERE status='delivered' AND id NOT IN (SELECT id FROM events WHERE status='delivered' ORDER BY accepted DESC LIMIT 1000)")

    def stats(self):
        with self.lock, self.db() as db:
            counts = dict(db.execute('SELECT status,count(*) FROM events GROUP BY status'))
            oldest = db.execute("SELECT min(accepted) FROM events WHERE status='pending'").fetchone()[0]
            return dict(counts, oldest_pending_age=max(0, time.time() - oldest) if oldest else 0)


class SettingsCache:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.value = None
        try:
            raw = json.loads(self.path.read_text())
            self.validate(raw)
            self.value = raw
        except (OSError, ValueError, TypeError, KeyError):
            pass

    @staticmethod
    def validate(value):
        import math
        if value['schema'] != 1 or type(value['camera_enabled']) is not bool:
            raise ValueError('Invalid authority cache')
        threshold, cooldown, retrieved = value['confidence_threshold'], value['alert_cooldown_seconds'], value['retrieved_at']
        if not (math.isfinite(threshold) and .10 <= threshold <= .99 and type(cooldown) is int and 1 <= cooldown <= 3600 and math.isfinite(retrieved) and retrieved > 0):
            raise ValueError('Invalid cached settings')

    def save(self, data):
        value = {k: data[k] for k in ('confidence_threshold', 'alert_cooldown_seconds', 'camera_enabled')}
        value.update(schema=1, retrieved_at=time.time())
        self.validate(value)
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix('.tmp')
            with temp.open('w') as stream:
                json.dump(value, stream)
                stream.flush()
                import os
                os.fsync(stream.fileno())
            temp.replace(self.path)
            self.value = value
