"""Deterministic Phase 4 regression tests for detector lifecycle, headless mode, freshness, and sources."""

import logging
import threading
import time
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from detector import detector as app
from detector.config import DetectorConfig, redact_rtsp_url, sanitize_error_text
from detector.models import HASHES
from detector.source import OpenCVSource, SourceOpenError
from detector.state import DetectorState
from detector.storage import SettingsCache
from detector.worker import NetworkWorker


def cfg(**kw):
    return DetectorConfig(_env_file=None, detector_api_key="test-key-" + "x" * 30, **kw)


class FakeFrame:
    def __init__(self, idx: int):
        self.idx = idx
        self.shape = (64, 64, 3)

    def tobytes(self):
        return f"frame-{self.idx}".encode()

    def copy(self):
        return self


def test_source_config_validation_and_rtsp_redaction(tmp_path):
    assert cfg().source_type == "webcam"
    assert cfg().camera_source == "laptop-webcam-0"

    with pytest.raises(ValidationError):
        cfg(source_type="video", video_path="")
    with pytest.raises(ValidationError):
        cfg(source_type="rtsp", rtsp_url="http://example.com/stream")
    with pytest.raises(ValidationError):
        cfg(reconnect_base_seconds=10, reconnect_max_seconds=5)

    rtsp = cfg(source_type="rtsp", rtsp_url="rtsp://admin:supersecret@10.0.0.5:554/cam1?token=abc")
    assert rtsp.camera_source == "rtsp://10.0.0.5:554/cam1"
    assert "supersecret" not in rtsp.camera_source
    assert "admin" not in rtsp.camera_source
    assert "supersecret" not in repr(rtsp)
    assert redact_rtsp_url("rtsps://user:pass@[::1]:8554/live") == "rtsps://[::1]:8554/live"
    sanitized = sanitize_error_text("Failed rtsp://admin:supersecret@10.0.0.5:554/cam1?token=abc", rtsp)
    assert "supersecret" not in sanitized

    vid = tmp_path / "sample.mp4"
    vid.write_bytes(b"not-a-real-mp4")
    vcfg = cfg(source_type="video", video_path=str(vid))
    assert vcfg.camera_source == "video-file:sample.mp4"


def test_offline_freshness_expiry_clock_jump_and_pause_policy(tmp_path):
    cache = SettingsCache(tmp_path / "settings.json")
    default = (0.35, 30)

    # No cache -> paused/unauthorized
    d0 = cache.evaluate_authority(1800, default, connected=False, now_wall=1000, now_mono=10)
    assert not d0.authorized and d0.source == "none"

    # Fresh enabled cache -> online when connected, cached when offline within 30m
    cache.save(
        {"confidence_threshold": 0.4, "alert_cooldown_seconds": 45, "camera_enabled": True},
        wall_now=1000,
        mono_now=10,
    )
    d_on = cache.evaluate_authority(1800, default, connected=True, now_wall=1010, now_mono=20)
    assert d_on.authorized and d_on.source == "online" and d_on.settings == (0.4, 45)
    d_off = cache.evaluate_authority(1800, default, connected=False, now_wall=2000, now_mono=1010)
    assert d_off.authorized and d_off.source == "cached"

    # Expired (>1800s) -> unauthorized, observable expired source
    d_exp = cache.evaluate_authority(1800, default, connected=False, now_wall=2801, now_mono=1811)
    assert not d_exp.authorized and d_exp.source == "expired"

    # Backward wall-clock jump (>60s) -> conservative expiry
    d_jump = cache.evaluate_authority(1800, default, connected=False, now_wall=900, now_mono=20)
    assert not d_jump.authorized and d_jump.source == "expired"

    # Disabled cache stays disabled even when expired
    cache.save(
        {"confidence_threshold": 0.4, "alert_cooldown_seconds": 45, "camera_enabled": False},
        wall_now=1000,
        mono_now=10,
    )
    assert not cache.evaluate_authority(1800, default, connected=False, now_wall=1050, now_mono=60).authorized
    assert not cache.evaluate_authority(1800, default, connected=False, now_wall=5000, now_mono=4010).authorized

    # Timed pause: stays paused before expiry, auto-resumes only if cache is fresh and not maintenance-locked
    cache.save(
        {
            "confidence_threshold": 0.35,
            "alert_cooldown_seconds": 30,
            "camera_enabled": False,
            "pause_until": "1970-01-01T00:20:00+00:00",  # 1200s
            "pause_reason": "Maintenance check",
            "maintenance_lock": False,
        },
        wall_now=1000,
        mono_now=10,
    )
    assert not cache.evaluate_authority(1800, default, connected=False, now_wall=1100, now_mono=110).authorized
    assert cache.evaluate_authority(1800, default, connected=False, now_wall=1250, now_mono=260).authorized
    # If cache expired at 3000 (>1800s), do not auto-resume!
    assert not cache.evaluate_authority(1800, default, connected=False, now_wall=3000, now_mono=2010).authorized

    # Maintenance lock never auto-resumes
    cache.save(
        {
            "confidence_threshold": 0.35,
            "alert_cooldown_seconds": 30,
            "camera_enabled": False,
            "pause_until": "1970-01-01T00:20:00+00:00",
            "maintenance_lock": True,
        },
        wall_now=1000,
        mono_now=10,
    )
    assert not cache.evaluate_authority(1800, default, connected=False, now_wall=1250, now_mono=260).authorized


def test_detector_state_and_heartbeat_payload(tmp_path):
    c = cfg(source_type="rtsp", rtsp_url="rtsp://user:secret@10.0.0.9:554/stream")
    st = DetectorState(c, "elephant_v2")
    assert st.compute_state() == "error"  # inference_ready=False initially
    st.update(inference_ready=True, detection_enabled=False)
    assert st.compute_state() == "paused"
    st.update(detection_enabled=True, camera_healthy=True, backend_connected=True, authority_source="online")
    assert st.compute_state() == "active"
    st.update(authority_source="cached", backend_connected=False, pending_events=2, oldest_pending_age_seconds=12.5)
    assert st.compute_state() == "degraded"
    payload = st.heartbeat_payload()
    assert payload["state"] == "degraded"
    assert payload["camera_source"] == "rtsp://10.0.0.9:554/stream"
    assert "secret" not in str(payload)
    assert payload["pending_events"] == 2
    assert payload["oldest_pending_age_seconds"] == 12.5
    assert st.heartbeat_payload(shutting_down=True)["shutting_down"] is True


def test_headless_and_preview_failure_isolation(tmp_path, monkeypatch):
    stop = threading.Event()
    calls = {"imshow": 0, "destroy": 0, "predict": 0, "submitted": 0}
    c = cfg(
        show_preview=True,
        queue_path=tmp_path / "q.db",
        settings_cache_path=tmp_path / "s.json",
        observation_interval_seconds=0.05,
        confirmation_hits=3,
        confirmation_window=5,
        confirmation_max_age_seconds=5,
    )

    class FakeSource:
        def __init__(self, *a, **kw):
            self.n = 0
            self.t0 = time.monotonic()

        def open(self):
            pass

        def read(self, stop_event=None):
            self.n += 1
            if self.n >= 5:
                stop.set()
            return SimpleNamespace(
                ok=True,
                eof=False,
                looped=False,
                frame=FakeFrame(self.n),
                observation_clock=self.t0 + self.n * 0.1,
                detected_at=None,
                media_ms=None,
            )

        def release(self):
            pass

    class FakeWorker:
        def __init__(self, config, model_name):
            self.state = DetectorState(config, model_name)
            self.authorized = True
            self.settings = (0.35, 30)
            self.active = False
            self.last_frame = 0.0
            self.cache = None

        def start(self):
            pass

        def is_alive(self):
            return False

        def submit(self, metadata, jpeg):
            calls["submitted"] += 1
            return True

    def broken_imshow(*a):
        calls["imshow"] += 1
        raise RuntimeError("No display available")

    def broken_destroy():
        calls["destroy"] += 1
        raise RuntimeError("No display available")

    box = SimpleNamespace(conf=[0.9], cls=[0], xyxy=[SimpleNamespace(tolist=lambda: [1, 1, 20, 20])])
    cv = SimpleNamespace(
        imshow=broken_imshow,
        waitKey=lambda _: -1,
        destroyAllWindows=broken_destroy,
        rectangle=lambda *a: None,
        putText=lambda *a: None,
        FONT_HERSHEY_SIMPLEX=0,
        imencode=lambda *a: (True, SimpleNamespace(tobytes=lambda: b"jpg")),
    )
    app.run_detector(
        c,
        model_loader=lambda _: (
            SimpleNamespace(predict=lambda *a, **kw: (calls.__setitem__("predict", calls["predict"] + 1) or [SimpleNamespace(boxes=[box])])),
            [0],
            HASHES["elephant_v2"],
        ),
        worker_factory=FakeWorker,
        preview_factory=lambda _: SimpleNamespace(latest=None, done=threading.Event(), start=lambda: None, cache=None),
        source_factory=FakeSource,
        stop_event=stop,
        cv_module=cv,
    )
    assert calls["imshow"] == 1  # Disabled after first failure
    assert calls["predict"] >= 3
    assert calls["submitted"] == 1

    # Strict headless mode: never calls imshow or destroyAllWindows
    calls["imshow"] = calls["destroy"] = 0
    stop2 = threading.Event()
    c_headless = cfg(
        show_preview=False,
        queue_path=tmp_path / "q2.db",
        settings_cache_path=tmp_path / "s2.json",
        observation_interval_seconds=0.05,
    )
    app.run_detector(
        c_headless,
        model_loader=lambda _: (SimpleNamespace(predict=lambda *a, **kw: [SimpleNamespace(boxes=[box])]), [0], HASHES["elephant_v2"]),
        worker_factory=FakeWorker,
        preview_factory=lambda _: SimpleNamespace(latest=None, done=threading.Event(), start=lambda: None, cache=None),
        source_factory=lambda *a, **kw: SimpleNamespace(
            open=lambda: None,
            read=lambda stop_event=None: (stop2.set() or SimpleNamespace(ok=True, eof=False, looped=False, frame=FakeFrame(1), observation_clock=0.1, detected_at=None, media_ms=None)),
            release=lambda: None,
        ),
        stop_event=stop2,
        cv_module=cv,
    )
    assert calls["imshow"] == 0 and calls["destroy"] == 0


def test_pause_resume_releases_camera_skips_inference_and_recovers(tmp_path):
    stop = threading.Event()
    events = {"open": 0, "release": 0, "predict": 0, "submitted": 0}
    c = cfg(
        show_preview=False,
        queue_path=tmp_path / "q.db",
        settings_cache_path=tmp_path / "s.json",
        observation_interval_seconds=0.05,
        confirmation_hits=3,
        confirmation_window=5,
        confirmation_max_age_seconds=5,
    )

    class FakeWorker:
        def __init__(self, config, model_name):
            self.state = DetectorState(config, model_name)
            self.authorized = True
            self.settings = (0.35, 30)
            self.active = False
            self.last_frame = 0.0
            self.cache = None
            self.step = 0

        def start(self):
            pass

        def is_alive(self):
            return False

        def submit(self, metadata, jpeg):
            events["submitted"] += 1
            return True

    worker_ref = {}

    def make_worker(config, model_name):
        w = FakeWorker(config, model_name)
        worker_ref["w"] = w
        return w

    class FakeSource:
        def __init__(self, *a, **kw):
            self.n = 0
            self.t0 = time.monotonic()

        def open(self):
            events["open"] += 1

        def read(self, stop_event=None):
            self.n += 1
            w = worker_ref["w"]
            # Pause after 2 positive frames (before 3-of-5 confirmation!), then resume!
            if self.n == 2:
                w.authorized = False
            elif self.n >= 5:
                stop.set()
            return SimpleNamespace(
                ok=True,
                eof=False,
                looped=False,
                frame=FakeFrame(self.n),
                observation_clock=self.t0 + self.n * 0.1,
                detected_at=None,
                media_ms=None,
            )

        def release(self):
            events["release"] += 1

    # Background thread re-enables after pause is observed
    def resume_later():
        for _ in range(50):
            if events["release"] >= 1:
                worker_ref["w"].authorized = True
                return
            time.sleep(0.02)

    threading.Thread(target=resume_later, daemon=True).start()
    box = SimpleNamespace(conf=[0.9], cls=[0], xyxy=[SimpleNamespace(tolist=lambda: [1, 1, 20, 20])])
    cv = SimpleNamespace(
        rectangle=lambda *a: None,
        putText=lambda *a: None,
        FONT_HERSHEY_SIMPLEX=0,
        imencode=lambda *a: (True, SimpleNamespace(tobytes=lambda: b"jpg")),
    )
    app.run_detector(
        c,
        model_loader=lambda _: (
            SimpleNamespace(predict=lambda *a, **kw: (events.__setitem__("predict", events["predict"] + 1) or [SimpleNamespace(boxes=[box])])),
            [0],
            HASHES["elephant_v2"],
        ),
        worker_factory=make_worker,
        preview_factory=lambda _: SimpleNamespace(latest=None, done=threading.Event(), start=lambda: None, cache=None),
        source_factory=FakeSource,
        stop_event=stop,
        cv_module=cv,
    )
    assert events["open"] >= 2
    assert events["release"] >= 1
    # Confirmation reset on pause, so 2 frames before + 3 frames after = 1 submitted event at frame 5
    assert events["submitted"] == 1


def test_camera_init_failure_and_bounded_reconnect_backoff(tmp_path):
    stop = threading.Event()
    c = cfg(
        show_preview=False,
        queue_path=tmp_path / "q.db",
        settings_cache_path=tmp_path / "s.json",
        reconnect_base_seconds=0.01,
        reconnect_max_seconds=0.02,
    )
    attempts = {"open": 0, "reads": 0}

    class FlakySource:
        def __init__(self, *a, **kw):
            pass

        def open(self):
            attempts["open"] += 1
            if attempts["open"] < 3:
                raise SourceOpenError("Camera busy", fatal=False)

        def read(self, stop_event=None):
            attempts["reads"] += 1
            if attempts["reads"] == 1:
                return SimpleNamespace(ok=False, eof=False)
            stop.set()
            return SimpleNamespace(ok=True, eof=False, looped=False, frame=FakeFrame(1), observation_clock=1.0, detected_at=None, media_ms=None)

        def release(self):
            pass

    class FakeWorker:
        def __init__(self, config, model_name):
            self.state = DetectorState(config, model_name)
            self.authorized = True
            self.settings = (0.35, 30)
            self.active = False
            self.last_frame = 0.0
            self.cache = None

        def start(self):
            pass

        def is_alive(self):
            return False

    cv = SimpleNamespace(rectangle=lambda *a: None, putText=lambda *a: None, FONT_HERSHEY_SIMPLEX=0)
    app.run_detector(
        c,
        model_loader=lambda _: (SimpleNamespace(predict=lambda *a, **kw: [SimpleNamespace(boxes=[])]), [0], HASHES["elephant_v2"]),
        worker_factory=FakeWorker,
        preview_factory=lambda _: SimpleNamespace(latest=None, done=threading.Event(), start=lambda: None, cache=None),
        source_factory=FlakySource,
        stop_event=stop,
        cv_module=cv,
    )
    assert attempts["open"] >= 3
    assert attempts["reads"] >= 2


def test_video_source_eof_timestamps_and_invalid_file(tmp_path):
    missing = tmp_path / "missing.mp4"
    c_missing = cfg(source_type="video", video_path=str(missing))
    with pytest.raises(SourceOpenError) as exc:
        OpenCVSource(c_missing, cv_module=SimpleNamespace()).open()
    assert exc.value.fatal is True

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"synthetic")
    c_vid = cfg(source_type="video", video_path=str(video), video_realtime=False, video_loop=False)

    class FakeCap:
        def __init__(self):
            self.idx = 0

        def isOpened(self):
            return True

        def get(self, prop):
            if prop == 5:  # FPS
                return 10.0
            if prop == 0:  # POS_MSEC
                return self.idx * 500.0
            return 0.0

        def read(self):
            if self.idx >= 2:
                return False, None
            self.idx += 1
            return True, FakeFrame(self.idx)

        def release(self):
            pass

    cv = SimpleNamespace(VideoCapture=lambda _: FakeCap(), CAP_PROP_FPS=5, CAP_PROP_POS_MSEC=0)
    src = OpenCVSource(c_vid, cv_module=cv)
    src.open()
    r1 = src.read()
    r2 = src.read()
    r3 = src.read()
    assert r1.ok and r1.media_ms == 500.0 and r1.observation_clock == 0.5
    assert r2.ok and r2.media_ms == 1000.0 and r2.observation_clock == 1.0
    assert (r2.detected_at - r1.detected_at).total_seconds() == pytest.approx(0.5)
    assert not r3.ok and r3.eof is True


def test_worker_delivers_pending_events_while_paused_and_reconciles(tmp_path):
    c = cfg(queue_path=tmp_path / "q.db", settings_cache_path=tmp_path / "s.json")
    worker = NetworkWorker(c, "elephant_v2")
    assert not worker.authorized  # Offline startup with no cache stays paused

    assert worker.submit(
        {
            "event_id": "11111111-1111-4111-8111-111111111111",
            "confidence": "0.8",
            "detected_at": "2026-12-29T00:00:00+00:00",
            "camera_source": "laptop-webcam-0",
            "model_name": "elephant_v2",
        },
        b"jpeg",
    )
    assert worker.outbox.stats()["pending"] == 1

    # Even while paused, deliver_once delivers pending events
    class FakeClient:
        def settings_document(self):
            return {"confidence_threshold": 0.35, "alert_cooldown_seconds": 30, "camera_enabled": True}

        def send_detection(self, metadata, jpeg):
            return {"id": "det-1"}

    worker.deliver_once(FakeClient())
    assert worker.outbox.stats().get("pending", 0) == 0
    assert worker.outbox.stats()["delivered"] == 1

    # Reconnection reconciles settings
    worker.state.update(inference_ready=True)
    worker.poll_settings(FakeClient())
    assert worker.authorized is True
    assert worker.state.compute_state() in ("active", "degraded")


def test_rtsp_source_never_logs_credentials(tmp_path, caplog):
    c = cfg(source_type="rtsp", rtsp_url="rtsp://admin:topsecret99@192.168.1.55:554/h264")
    cv = SimpleNamespace(
        CAP_FFMPEG=1900,
        VideoCapture=lambda *a: SimpleNamespace(isOpened=lambda: False, release=lambda: None),
    )
    src = OpenCVSource(c, cv_module=cv)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(SourceOpenError) as exc:
            src.open()
    assert "topsecret99" not in str(exc.value)
    assert "topsecret99" not in caplog.text
