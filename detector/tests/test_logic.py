import pytest

from detector.logic import EventGate, elephant_class_ids


def test_below_threshold_and_other_class():
    gate = EventGate()
    assert not gate.eligible("elephant", 0.59, 0.60, 30, 0)
    assert not gate.eligible("cow", 0.99, 0.60, 30, 0)
    assert not gate.eligible("elephant", float("nan"), 0.60, 30, 0)


def test_elephant_cooldown_and_expiry():
    gate = EventGate()
    assert gate.eligible("elephant", 0.60, 0.60, 30, 100)
    gate.mark(100)
    assert not gate.eligible("elephant", 0.99, 0.60, 30, 129.99)
    assert gate.eligible("elephant", 0.99, 0.60, 30, 130)


def test_names_support_custom_and_coco():
    assert elephant_class_ids({0: "elephant"}) == [0]
    assert elephant_class_ids({0: "person", 20: "elephant"}) == [20]
    assert elephant_class_ids(["elephant"]) == [0]
    with pytest.raises(ValueError):
        elephant_class_ids({0: "cow"})
