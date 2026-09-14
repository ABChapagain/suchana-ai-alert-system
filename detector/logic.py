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
