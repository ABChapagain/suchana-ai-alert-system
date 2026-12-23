from dataclasses import dataclass


def elephant_class_ids(names: dict[int, str] | list[str]) -> list[int]:
    entries = names.items() if isinstance(names, dict) else enumerate(names)
    ids = [int(index) for index, name in entries if name.strip().lower() == "elephant"]
    if not ids:
        raise ValueError("Model class names do not include elephant; check the trained dataset")
    return ids


@dataclass
class EventGate:
    """Monotonic time avoids cooldown errors when the system clock changes."""

    last_event: float | None = None

    def eligible(
        self, label: str, confidence: float, threshold: float, cooldown: int, now: float
    ) -> bool:
        return (
            label.lower() == "elephant"
            and threshold <= confidence <= 1
            and (self.last_event is None or now - self.last_event >= cooldown)
        )

    def mark(self, now: float):
        self.last_event = now


class ConfirmationWindow:
    """One boolean per distinct observed frame; monotonic expiry and bounded history."""

    def __init__(self, hits=3, window=5, max_age=5.0, interval=0.5):
        from collections import deque
        if not 1 <= hits <= window or interval <= 0 or max_age <= (hits - 1) * interval:
            raise ValueError('Invalid confirmation configuration')
        self.hits, self.max_age, self.interval = hits, max_age, interval
        self.observations = deque(maxlen=window)
        self.last_frame = None
        self.last_time = None
        self.settings = None

    def reset(self):
        self.observations.clear()
        self.last_frame = self.last_time = self.settings = None

    def observe(self, frame_id, positive, now, settings=None):
        if self.settings != settings:
            self.reset()
            self.settings = settings
        while self.observations and now - self.observations[0][0] >= self.max_age:
            self.observations.popleft()
        if frame_id == self.last_frame or any(frame_id == identifier for _, _, identifier in self.observations):
            return False
        if self.last_time is not None and now - self.last_time < self.interval:
            return False
        self.last_frame, self.last_time = frame_id, now
        self.observations.append((now, bool(positive), frame_id))
        return bool(positive) and sum(hit for _, hit, _ in self.observations) >= self.hits
