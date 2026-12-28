from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

from app.utils.documents import utcnow


def test_concurrent_duplicate_and_conflict(client, upload):
    identifier = str(uuid4())
    original = (utcnow() - timedelta(days=3)).isoformat()
    with ThreadPoolExecutor(4) as pool:
        responses = list(pool.map(lambda _: upload(event_id=identifier, detected_at=original), range(4)))
    assert sorted(r.status_code for r in responses) == [200, 200, 200, 201]
    assert client.test_db.detections.count_documents({}) == 1
    assert client.test_db.alerts.count_documents({}) == 1
    assert upload(event_id=identifier, detected_at=original, confidence='.9').status_code == 409
    # Simulate crash between durable detection and alert insert; retry repairs one alert.
    client.test_db.alerts.delete_many({})
    assert upload(event_id=identifier, detected_at=original).status_code == 200
    assert client.test_db.alerts.count_documents({}) == 1


def test_local_outage_restart_and_lost_ack_experiment(client, tmp_path, monkeypatch):
    import io
    from unittest.mock import AsyncMock

    import httpx
    from PIL import Image

    from detector.api_client import ApiClient
    from detector.config import DetectorConfig
    from detector.worker import NetworkWorker

    monkeypatch.setattr('app.routes.detections.notify', AsyncMock())
    cfg = DetectorConfig(_env_file=None, detector_api_key='test-detector-' + 'b' * 40,
                         queue_path=tmp_path/'events.db', settings_cache_path=tmp_path/'settings.json')
    worker = NetworkWorker(cfg, 'elephant_v2')
    state = {'offline': True, 'lose_ack': False, 'duplicates': 0}

    def transport(request):
        if state['offline']:
            raise httpx.ConnectError('simulated refusal', request=request)
        response = client.request(request.method, request.url.path, content=request.read(), headers=dict(request.headers))
        if response.status_code == 200:
            state['duplicates'] += 1
        if state['lose_ack']:
            state['lose_ack'] = False
            raise httpx.ReadTimeout('simulated lost acknowledgement', request=request)
        return httpx.Response(response.status_code, json=response.json())

    image = io.BytesIO()
    Image.new('RGB', (32, 32)).save(image, 'JPEG')
    original = (utcnow() - timedelta(days=2)).isoformat()
    for i in range(3):
        metadata = dict(event_id=str(uuid4()), camera_source=f'camera-{i}', detected_at=original,
                        model_name='elephant_v2', confidence='.8')
        assert worker.submit(metadata, image.getvalue())
    with httpx.Client(base_url='http://test', headers={'X-Detector-Key':cfg.detector_api_key.get_secret_value()}, transport=httpx.MockTransport(transport)) as http:
        api = ApiClient(cfg, http)
        worker.deliver_once(api)
        assert worker.outbox.stats()['pending'] == 3
        # Restart worker object on same persisted queue; no state copied in memory.
        worker = NetworkWorker(cfg, 'elephant_v2')
        state.update(offline=False, lose_ack=True)
        for _ in range(4):
            with worker.outbox.db() as db:
                db.execute('UPDATE events SET retry_at=0')
            worker.deliver_once(api)
    assert worker.outbox.stats().get('pending', 0) == 0
    assert worker.outbox.stats()['delivered'] == 3
    assert client.test_db.detections.count_documents({}) == 3
    assert client.test_db.alerts.count_documents({}) == 3
    assert state['duplicates'] == 1
    assert all(r['detected_at_original'] == original for r in client.test_db.detections.find({}))


def test_mongo_insert_lost_ack_retains_evidence(client, upload, monkeypatch):
    from pymongo.errors import ServerSelectionTimeoutError

    detections = client.app.state.db.detections
    insert = detections.insert_one

    async def committed_but_lost_ack(document):
        await insert(document)
        raise ServerSelectionTimeoutError('lost insert acknowledgement')

    monkeypatch.setattr(detections, 'insert_one', committed_but_lost_ack)
    monkeypatch.setattr(client.app.state.db, 'detections', detections, raising=False)
    identifier, timestamp = str(uuid4()), utcnow().isoformat()
    assert upload(event_id=identifier, detected_at=timestamp).status_code == 503
    assert client.test_db.detections.count_documents({}) == 1
    assert len(list(client.app.state.config.upload_dir.glob('*.jpg'))) == 1
    assert upload(event_id=identifier, detected_at=timestamp).status_code == 200
    assert client.test_db.alerts.count_documents({}) == 1
