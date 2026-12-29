"""Unified capture source abstraction for webcam, recorded video, and RTSP streams."""

import math
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from detector.config import sanitize_error_text


class SourceOpenError(RuntimeError):
    def __init__(self, message: str, *, fatal: bool = False):
        super().__init__(message)
        self.fatal = fatal


@dataclass
class FrameResult:
    ok: bool
    eof: bool = False
    looped: bool = False
    frame: object | None = None
    observation_clock: float = 0.0
    detected_at: datetime | None = None
    media_ms: float | None = None


class OpenCVSource:
    def __init__(self, config, cv_module=None):
        self.config = config
        if cv_module is None:
            import cv2 as cv_module
        self.cv = cv_module
        self.cap = None
        self.fps = 25.0
        self.frame_index = 0
        self.loop_offset_s = 0.0
        self.start_mono = 0.0
        self.start_utc = datetime.now(UTC)

    def open(self):
        self.release()
        source_type = self.config.source_type
        if source_type == "video":
            path = self.config.resolved_video_path()
            if not path.is_file():
                raise SourceOpenError(f"Video file not found: {path.name}", fatal=True)
            cap = self.cv.VideoCapture(str(path))
            if not cap or not cap.isOpened():
                if cap:
                    cap.release()
                raise SourceOpenError(f"Unsupported or unreadable video file: {path.name}", fatal=True)
            raw_fps = float(cap.get(getattr(self.cv, "CAP_PROP_FPS", 5)) or 0.0)
            self.fps = raw_fps if math.isfinite(raw_fps) and 0 < raw_fps <= 240 else 25.0
            self.cap = cap
            self.frame_index = 0
            self.loop_offset_s = 0.0
            self.start_mono = time.monotonic()
            self.start_utc = datetime.now(UTC)
            return

        if source_type == "rtsp":
            url = self.config.rtsp_url.get_secret_value()
            backend = getattr(self.cv, "CAP_FFMPEG", None)
            try:
                cap = self.cv.VideoCapture(url, backend) if backend is not None else self.cv.VideoCapture(url)
            except TypeError:
                cap = self.cv.VideoCapture(url)
            if not cap or not cap.isOpened():
                if cap:
                    cap.release()
                raise SourceOpenError(
                    sanitize_error_text(f"RTSP stream unavailable: {self.config.camera_source}", self.config),
                    fatal=False,
                )
            self.cap = cap
            return

        cap = self.cv.VideoCapture(self.config.camera_index)
        if not cap or not getattr(cap, "isOpened", lambda: True)():
            if cap:
                cap.release()
            raise SourceOpenError(f"Webcam {self.config.camera_index} unavailable", fatal=False)
        self.cap = cap

    def read(self, stop_event=None) -> FrameResult:
        if self.cap is None:
            return FrameResult(ok=False)
        ok, frame = self.cap.read()
        if self.config.source_type != "video":
            if not ok:
                return FrameResult(ok=False)
            return FrameResult(
                ok=True,
                frame=frame,
                observation_clock=time.monotonic(),
                detected_at=datetime.now(UTC),
            )

        if not ok:
            if not self.config.video_loop:
                return FrameResult(ok=False, eof=True)
            # Explicit loop mode: advance media clock offset and rewind.
            self.loop_offset_s += max(self.frame_index / self.fps, 1.0 / self.fps)
            self.frame_index = 0
            self.cap.set(getattr(self.cv, "CAP_PROP_POS_FRAMES", 1), 0)
            ok, frame = self.cap.read()
            if not ok:
                return FrameResult(ok=False, eof=True)
            self.start_mono = time.monotonic()
            looped = True
        else:
            looped = False

        pos_msec = float(self.cap.get(getattr(self.cv, "CAP_PROP_POS_MSEC", 0)) or 0.0)
        media_ms = pos_msec if math.isfinite(pos_msec) and pos_msec > 0 else (self.frame_index * 1000.0 / self.fps)
        self.frame_index += 1

        if self.config.video_realtime:
            target = self.start_mono + (media_ms / 1000.0)
            remaining = target - time.monotonic()
            if remaining > 0:
                if stop_event is not None:
                    stop_event.wait(min(remaining, 1.0))
                else:
                    time.sleep(min(remaining, 1.0))
            return FrameResult(
                ok=True,
                looped=looped,
                frame=frame,
                observation_clock=time.monotonic(),
                detected_at=datetime.now(UTC),
                media_ms=media_ms,
            )

        # Offline accelerated mode: use source-media timestamps for confirmation & cooldown.
        obs_clock = self.loop_offset_s + (media_ms / 1000.0)
        return FrameResult(
            ok=True,
            looped=looped,
            frame=frame,
            observation_clock=obs_clock,
            detected_at=self.start_utc + timedelta(seconds=obs_clock),
            media_ms=media_ms,
        )

    def release(self):
        if self.cap is not None:
            try:
                self.cap.release()
            finally:
                self.cap = None
