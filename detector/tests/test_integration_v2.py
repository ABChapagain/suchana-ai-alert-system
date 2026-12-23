from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from detector.config import DetectorConfig
from detector.logic import ConfirmationWindow
from detector.models import HASHES, load_model, validate_classes


def config(**kw):
    return DetectorConfig(_env_file=None, detector_api_key='test', **kw)


def test_profiles():
    assert validate_classes('elephant_v2', {0: 'elephant'}) == [0]
    names = {i: str(i) for i in range(80)}
    names[20] = 'elephant'
    assert validate_classes('coco', names) == [20]
    with pytest.raises(ValueError):
        validate_classes('elephant_v2', names)
    with pytest.raises(ValueError):
        validate_classes('coco', {0: 'elephant'})


def test_missing_and_corrupted(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model(config(yolo_model_path=str(tmp_path / 'missing.pt')))
    bad = tmp_path / 'bad.pt'
    bad.write_bytes(b'bad')
    with pytest.raises(ValueError, match='checksum mismatch'):
        load_model(config(yolo_model_path=str(bad)))


@pytest.mark.parametrize('kw', [{'model_profile': 'invalid'}, {'confirmation_hits': 6}, {'confirmation_max_age_seconds': 0.5}, {'observation_interval_seconds': 0}])
def test_bad_config(kw):
    with pytest.raises(ValidationError):
        config(**kw)


def test_paths_and_verified_loader(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    model, ids, sha = load_model(config(), factory=lambda path: SimpleNamespace(names={0: 'elephant'}))
    assert ids == [0] and sha == HASHES['elephant_v2']
    assert config().confidence_threshold == 0.35


def test_single_and_insufficient():
    gate = ConfirmationWindow()
    assert not any(gate.observe(i, hit, i * 0.5) for i, hit in enumerate([True, False, False, False, False, True]))


def test_three_frames_not_three_elephants():
    gate = ConfirmationWindow()
    assert not gate.observe('a', [1, 2, 3], 0)
    assert not gate.observe('b', True, 0.5)
    assert gate.observe('c', True, 1)


def test_negative_and_window_eviction():
    gate = ConfirmationWindow()
    hits = [True, True, False, False, False, True]
    assert not any(gate.observe(i, hit, i * 0.5) for i, hit in enumerate(hits))


def test_expiration():
    gate = ConfirmationWindow()
    gate.observe(1, True, 0)
    gate.observe(2, True, 0.5)
    assert not gate.observe(3, True, 6)


@pytest.mark.parametrize('reason', ['camera_interruption', 'pause_resume'])
def test_reset(reason):
    gate = ConfirmationWindow()
    gate.observe(1, True, 0)
    gate.observe(2, True, 0.5)
    gate.reset()
    assert not gate.observe(3, True, 1)


def test_duplicate_and_cadence():
    gate = ConfirmationWindow()
    assert not gate.observe('a', True, 0)
    assert not gate.observe('a', True, 0.5)
    assert not gate.observe('b', True, 0.6)
    assert not gate.observe('a', True, 1.2)
    assert not gate.observe('c', True, 0.7)
    assert gate.observe('d', True, 1.2)


def test_settings_change_resets():
    gate = ConfirmationWindow()
    gate.observe(1, True, 0, 0.35)
    gate.observe(2, True, 0.5, 0.35)
    assert not gate.observe(3, True, 1, 0.5)


@pytest.mark.parametrize('interruption', ['camera', 'pause'])
def test_capture_loop_resets_confirmation(monkeypatch, interruption):
    import sys
    import threading

    from detector import detector as app

    state = {'frame': 0, 'clock': 0.0, 'shown': 0, 'sent': []}
    cfg = config()
    preview = SimpleNamespace(enabled_until=10000, latest=None, done=threading.Event(), start=lambda: None)

    class Frame:
        def tobytes(self):
            return str(state['frame']).encode()

        def copy(self):
            return self

    class Camera:
        def read(self):
            state['frame'] += 1
            if interruption == 'camera' and state['frame'] == 3:
                return False, None
            return True, Frame()

        def release(self):
            pass

    class Worker:
        active = False
        last_frame = 0
        settings = (0.35, 30)

        def start(self):
            pass

        def submit(self, metadata, jpeg):
            state['sent'].append(state['frame'])
            return True

        def is_alive(self):
            return False

    box = SimpleNamespace(conf=[0.8], cls=[0], xyxy=[SimpleNamespace(tolist=lambda: [1, 1, 10, 10])])

    def key(_):
        state['shown'] += 1
        if interruption == 'pause' and state['shown'] == 2:
            preview.enabled_until = 0
        return ord('q') if state['shown'] == 5 else -1

    cv = SimpleNamespace(VideoCapture=lambda _: Camera(), destroyAllWindows=lambda: None,
                         rectangle=lambda *a: None, putText=lambda *a: None,
                         FONT_HERSHEY_SIMPLEX=0, imshow=lambda *a: None, waitKey=key,
                         imencode=lambda *a: (True, SimpleNamespace(tobytes=lambda: b'jpeg')))

    def clock():
        state['clock'] += 0.15
        return state['clock']

    monkeypatch.setitem(sys.modules, 'cv2', cv)
    monkeypatch.setattr(app, 'DetectorConfig', lambda: cfg)
    monkeypatch.setattr(app, 'load_model', lambda _: (SimpleNamespace(predict=lambda *a, **kw: [SimpleNamespace(boxes=[box])]), [0], HASHES['elephant_v2']))
    monkeypatch.setattr(app, 'NetworkWorker', lambda *a: Worker())
    monkeypatch.setattr(app, 'Preview', lambda _: preview)
    monkeypatch.setattr(app.time, 'monotonic', clock)
    monkeypatch.setattr(app.time, 'sleep', lambda _: setattr(preview, 'enabled_until', 10000))
    app.main()
    assert state['sent'] == [6 if interruption == 'camera' else 5]
