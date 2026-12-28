import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from detector.api_client import DeliveryError
from detector.config import DetectorConfig
from detector.storage import Outbox, SettingsCache
from detector.worker import NetworkWorker, retry_delay


def event():
    return dict(event_id=str(uuid4()), camera_source='camera', detected_at='2026-12-23T00:00:00+00:00', model_name='elephant_v2', confidence='.8')


def test_atomic_accept_and_restart(tmp_path):
    path = tmp_path / 'q.db'
    q = Outbox(path)
    with ThreadPoolExecutor(8) as pool:
        accepted = list(pool.map(lambda _: q.accept(event(), b'jpeg', 30, now=10, wall=100), range(20)))
    assert sum(accepted) == 1
    restarted = Outbox(path)
    assert restarted.stats()['pending'] == 1
    assert not restarted.accept(event(), b'jpeg', 30, now=1, wall=110)
    assert restarted.accept(event(), b'jpeg', 30, now=2, wall=130)


def test_capacity_and_failure_do_not_consume_cooldown(tmp_path, monkeypatch):
    q = Outbox(tmp_path / 'q.db', max_events=1)
    assert q.accept(event(), b'a', 30, now=0, wall=100)
    with pytest.raises(OSError):
        q.accept(event(), b'a', 30, now=30, wall=130)
    assert q.last['camera'] == 0
    identifier = q.due()[0]
    q.outcome(identifier, 'delivered')
    assert q.accept(event(), b'a', 30, now=30, wall=130)
    q2 = Outbox(tmp_path / 'q2.db')
    monkeypatch.setattr(q2, 'db', lambda: (_ for _ in ()).throw(OSError('disk failure')))
    with pytest.raises(OSError):
        q2.accept(event(), b'a', 30)
    assert not q2.last


def test_settings_authority_and_atomic_cache(tmp_path):
    path = tmp_path / 'settings.json'
    cache = SettingsCache(path)
    assert cache.value is None
    value = dict(camera_enabled=False, confidence_threshold=.35, alert_cooldown_seconds=30)
    cache.save(value)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        cache.save(dict(value, confidence_threshold=float('nan')))
    assert path.read_bytes() == before
    assert SettingsCache(path).value['camera_enabled'] is False
    assert json.loads(before)['schema'] == 1


def test_outage_recovery_auth_rejection_and_lost_ack(tmp_path):
    cfg = DetectorConfig(_env_file=None, detector_api_key='test', queue_path=tmp_path/'q.db', settings_cache_path=tmp_path/'s.json')
    worker = NetworkWorker(cfg, 'elephant_v2')
    original = event()
    assert worker.submit(original, b'jpeg')
    stored = {}

    class Client:
        failure = 'timeout'

        def send_detection(self, metadata, jpeg):
            assert metadata == original and jpeg == b'jpeg'
            if self.failure == 'timeout':
                raise DeliveryError('timeout')
            if self.failure == 'auth':
                raise DeliveryError('HTTP401', retryable=True)
            if self.failure == 'reject':
                raise DeliveryError('HTTP422', retryable=False)
            stored.setdefault(metadata['event_id'], {'id': 'durable-record'})
            if self.failure == 'lost_ack':
                raise DeliveryError('lost acknowledgement')
            return stored[metadata['event_id']]

    client = Client()
    for failure in ['timeout', 'auth', 'lost_ack', None]:
        client.failure = failure
        with worker.outbox.db() as db:
            db.execute('UPDATE events SET retry_at=0')
        worker.deliver_once(client)
    assert len(stored) == 1
    assert worker.outbox.stats()['delivered'] == 1
    assert worker.outbox.due() is None
    assert retry_delay(100, lambda: 1) <= 300
    assert retry_delay(1, lambda: 0) == 1.5
    other = event()
    assert worker.outbox.accept(other, b'x', 30, now=10**9, wall=10**10)
    worker.outbox.outcome(other['event_id'], 'rejected', 'HTTP422')
    assert worker.outbox.stats()['rejected'] == 1


def test_conflicting_local_uuid(tmp_path):
    q = Outbox(tmp_path/'q.db')
    e = event()
    assert q.accept(e, b'a', 30)
    assert not q.accept(e, b'a', 30)
    with pytest.raises(ValueError):
        q.accept(dict(e, confidence='.9'), b'a', 30)


@pytest.mark.parametrize('enabled', [True, False, None])
def test_preview_outage_respects_cached_authority(tmp_path, monkeypatch, enabled):
    import sys
    from types import SimpleNamespace

    import httpx

    from detector import preview as module

    cfg = DetectorConfig(_env_file=None, detector_api_key='test')
    preview = module.Preview(cfg)
    preview.cache = SettingsCache(tmp_path/'s.json')
    if enabled is not None:
        preview.cache.save(dict(camera_enabled=enabled, confidence_threshold=.35, alert_cooldown_seconds=30))
    monkeypatch.setitem(sys.modules, 'cv2', SimpleNamespace())

    def offline(request):
        raise httpx.ConnectError('offline', request=request)

    http = httpx.Client(base_url='http://test', transport=httpx.MockTransport(offline))
    monkeypatch.setattr(module, 'ApiClient', lambda _: SimpleNamespace(client=http))
    monkeypatch.setattr(preview.done, 'wait', lambda _: preview.done.set())
    preview.run()
    assert preview.enabled_until == (float('inf') if enabled else 0)


def test_graceful_shutdown_retains_pending(tmp_path, monkeypatch):
    from detector import worker as module

    cfg = DetectorConfig(_env_file=None, detector_api_key='test', queue_path=tmp_path/'q.db', settings_cache_path=tmp_path/'s.json')
    worker = NetworkWorker(cfg, 'v2')
    assert worker.submit(event(), b'x')
    closed = []

    class Client:
        def heartbeat(self, *args):
            pass

        def close(self):
            closed.append(True)

    monkeypatch.setattr(module, 'ApiClient', lambda _: Client())
    worker.stop_event.set()
    worker.start()
    worker.join(3)
    assert not worker.is_alive() and closed == [True]
    assert Outbox(cfg.queue_path).stats()['pending'] == 1
