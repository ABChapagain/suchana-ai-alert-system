"""Tests for COCO elephant class filtering, remapping, and baseline metric math."""

from ml.scripts.evaluate_baseline import (
    evaluate_predictions,
    filter_and_remap_predictions,
    resolve_elephant_class_id,
)
from ml.scripts.evaluate_custom import verify_custom_single_class


def test_verify_custom_single_class():
    assert verify_custom_single_class({0: "elephant"}) == 0
    assert verify_custom_single_class(["elephant"]) == 0
    import pytest

    with pytest.raises(ValueError, match="single class"):
        verify_custom_single_class({0: "elephant", 1: "buffalo"})
    filtered = filter_and_remap_predictions([(0, 0.85, 10, 10, 40, 40)], 0)
    assert len(filtered) == 1 and filtered[0]["class_id"] == 0


def test_resolve_and_filter_coco_elephant_only():
    names = {0: "person", 19: "cow", 20: "elephant", 21: "bear"}
    eid = resolve_elephant_class_id(names)
    assert eid == 20
    filtered = filter_and_remap_predictions(
        [
            (0, 0.95, 10, 10, 50, 50),   # person -> dropped
            (19, 0.90, 10, 10, 50, 50),  # cow -> dropped
            (20, 0.75, 20, 20, 80, 80),  # elephant -> remapped to 0
        ],
        eid,
    )
    assert len(filtered) == 1
    assert filtered[0]["class_id"] == 0
    assert filtered[0]["conf"] == 0.75


def test_evaluate_predictions_metrics():
    gt = {
        "pos1": [(10.0, 10.0, 50.0, 50.0)],
        "neg1": [],
    }
    preds = {
        "pos1": [{"class_id": 0, "conf": 0.9, "xyxy": (10.0, 10.0, 50.0, 50.0)}],
        "neg1": [{"class_id": 0, "conf": 0.6, "xyxy": (0.0, 0.0, 20.0, 20.0)}],
    }
    res = evaluate_predictions(gt, preds, ["pos1", "neg1"], conf_threshold=0.5)
    assert res["tp"] == 1
    assert res["fp"] == 1
    assert res["fn"] == 0
    assert res["precision"] == 0.5
    assert res["recall"] == 1.0
    assert res["negative_fp_images"] == 1
    assert res["negative_fpr"] == 1.0
    assert res["map50"] == 1.0
