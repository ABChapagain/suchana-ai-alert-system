"""Deterministic synthetic unit tests for continuous-video matching, metrics, and harness."""

from types import SimpleNamespace

import pytest

from detector.config import DetectorConfig
from ml.scripts.evaluate_video import (
    GroundTruthEvent,
    PredictedEvent,
    aggregate_metrics,
    evaluate_single_video,
    match_video_events,
)


def _pred(vid: str, pid: str, t: float) -> PredictedEvent:
    return PredictedEvent(
        video_id=vid,
        pred_event_id=pid,
        pred_time_seconds=t,
        confidence=0.8,
        inference_ms=10.0,
        end_to_end_ms=12.0,
    )


def test_matching_recall_precision_duplicates_ignored_and_empty_denominators():
    # Video 1: 2 GT events ([10, 20], [60, 75]), 1 ignored interval ([30, 35]), duration=120s
    # Predictions:
    # - t=11.5 (matches ev1, latency=1.5s)
    # - t=14.0 (duplicate inside ev1 -> counted as duplicate_alerts, NOT inflating recall)
    # - t=32.0 (inside ignored interval -> ignored_predictions)
    # - t=95.0 (false alarm)
    # - ev2 [60, 75] has no prediction -> missed
    gt1 = [
        GroundTruthEvent("v1", "ev1", 10.0, 20.0, species="asian_elephant"),
        GroundTruthEvent("v1", "ev_ign", 30.0, 35.0, is_ignored=True),
        GroundTruthEvent("v1", "ev2", 60.0, 75.0, species="african_elephant"),
    ]
    preds1 = [
        _pred("v1", "p1", 11.5),
        _pred("v1", "p2", 14.0),
        _pred("v1", "p3", 32.0),
        _pred("v1", "p4", 95.0),
    ]
    out1 = match_video_events(gt1, preds1, video_duration_seconds=120.0)
    assert out1["gt_count"] == 2
    assert out1["matched_count"] == 1
    assert out1["missed_count"] == 1
    assert out1["false_alarm_count"] == 1
    assert out1["duplicate_alert_count"] == 1
    assert out1["ignored_prediction_count"] == 1
    # Negative seconds = 120 - (10 + 5 + 15) = 90s
    assert out1["negative_seconds"] == pytest.approx(90.0)
    assert out1["confirmation_latencies"] == [pytest.approx(1.5)]

    # Video 2: Empty negative footage (90s, 0 GT, 0 FA)
    out2 = match_video_events([], [], video_duration_seconds=90.0)
    assert out2["negative_seconds"] == pytest.approx(90.0)

    # Aggregate: total neg = 180s = 0.05 hr; 1 FA -> 20.0 FA/hr; recall=0.5, precision=0.5, F1=0.5
    agg = aggregate_metrics([out1, out2])
    assert agg["gt_events"] == 2
    assert agg["matched_events"] == 1
    assert agg["missed_events"] == 1
    assert agg["false_alarm_events"] == 1
    assert agg["duplicate_alerts"] == 1
    assert agg["event_recall"] == pytest.approx(0.5)
    assert agg["event_precision"] == pytest.approx(0.5)
    assert agg["event_f1"] == pytest.approx(0.5)
    assert agg["false_alarms_per_hour"] == pytest.approx(20.0)
    assert agg["confirmation_latency_seconds"]["median"] == pytest.approx(1.5)


def test_zero_event_denominator_handling():
    out = match_video_events([], [], video_duration_seconds=0.0)
    agg = aggregate_metrics([out])
    assert agg["event_recall"] is None
    assert agg["event_precision"] is None
    assert agg["event_f1"] is None
    assert agg["false_alarms_per_hour"] is None
    assert agg["confirmation_latency_seconds"] == {
        "n": 0,
        "min": None,
        "median": None,
        "mean": None,
        "p90": None,
        "max": None,
    }


def test_evaluate_single_video_confirmation_delay_cooldown_and_eof(tmp_path):
    vid = tmp_path / "synthetic.mp4"
    vid.write_bytes(b"synthetic")

    # 10 frames at 0.5s intervals (0.5s .. 5.0s); frames 1..8 positive -> 3-of-5 confirms at t=1.5s, cooldown=30s suppresses frames 4..8!
    class FakeCap:
        def __init__(self):
            self.idx = 0

        def isOpened(self):
            return True

        def get(self, prop):
            if prop == 5:
                return 2.0
            return self.idx * 500.0

        def read(self):
            if self.idx >= 10:
                return False, None
            self.idx += 1
            i = self.idx
            return True, SimpleNamespace(shape=(32, 32, 3), tobytes=lambda n=i: f"f-{n}".encode())

        def release(self):
            pass

    box = SimpleNamespace(conf=[0.9], cls=[0], xyxy=[SimpleNamespace(tolist=lambda: [1, 1, 10, 10])])
    fake_model = SimpleNamespace(predict=lambda *a, **kw: [SimpleNamespace(boxes=[box])])
    cv = SimpleNamespace(VideoCapture=lambda _: FakeCap(), CAP_PROP_FPS=5, CAP_PROP_POS_MSEC=0)
    cfg = DetectorConfig(
        _env_file=None,
        detector_api_key="eval-" + "0" * 32,
        confidence_threshold=0.35,
        alert_cooldown_seconds=30,
        confirmation_hits=3,
        confirmation_window=5,
        observation_interval_seconds=0.5,
        confirmation_max_age_seconds=5.0,
    )
    preds, stats = evaluate_single_video(
        video_id="syn1",
        video_path=vid,
        model=fake_model,
        class_ids=[0],
        config=cfg,
        realtime=False,
        cv_module=cv,
    )
    assert stats["frames_read"] == 10
    assert len(preds) == 1
    assert preds[0].pred_time_seconds == pytest.approx(1.5)


def test_strict_within_event_matching_and_annotator_helpers(tmp_path):
    # Prediction at t=22.0s falls within 5.0s tail of [10.0, 20.0], but NOT within strict 0.0s!
    gt = [GroundTruthEvent("v1", "ev1", 10.0, 20.0)]
    preds = [_pred("v1", "p1", 22.0)]
    tol5 = match_video_events(gt, preds, 30.0, tail_tolerance_seconds=5.0)
    strict = match_video_events(gt, preds, 30.0, tail_tolerance_seconds=0.0)
    assert tol5["matched_count"] == 1 and tol5["false_alarm_count"] == 0
    assert strict["matched_count"] == 0 and strict["false_alarm_count"] == 1

    # Annotator helpers: append, undo, manifest status update & pending list
    from ml.tools.video_annotator import (
        append_annotation,
        load_annotations,
        pending_videos_from_manifest,
        undo_last_annotation,
        update_manifest_status,
    )

    ann = tmp_path / "ann.csv"
    append_annotation(ann, {"video_id": "v1", "gt_event_id": "v1_ev001", "start_seconds": 1.0, "end_seconds": 4.0})
    append_annotation(ann, {"video_id": "v1", "gt_event_id": "v1_ev002", "start_seconds": 10.0, "end_seconds": 12.0})
    assert len(load_annotations(ann)) == 2
    removed = undo_last_annotation(ann, "v1")
    assert removed["gt_event_id"] == "v1_ev002"
    assert len(load_annotations(ann)) == 1

    man = tmp_path / "manifest.csv"
    man.write_text("video_id,relative_path,annotation_status\nv1,a.mp4,pending\nv2,b.mp4,pending\n")
    assert len(pending_videos_from_manifest(man)) == 2
    update_manifest_status(man, "v1", "reviewed_negative")
    pending = pending_videos_from_manifest(man)
    assert [r["video_id"] for r in pending] == ["v2"]


def test_prepare_video_manifest_preserves_manual_fields(tmp_path):
    from ml.scripts.prepare_video_manifest import build_inventory_and_manifest

    raw = tmp_path / "raw"
    raw.mkdir()
    bad = raw / "corrupt.mp4"
    bad.write_bytes(b"not-a-video")
    man = tmp_path / "video_manifest.csv"
    man.write_text(
        "video_id,relative_path,source_url,creator,licence,redistribution_permission,sha256,duration_seconds,fps,resolution,species,lighting,camera_type,scene_group,category,annotation_status,review_status,split,notes\n"
        "corrupt,raw/corrupt.mp4,https://example.org/v,Author,CC-BY,yes,abc,0,0,unknown,asian_elephant,daylight,handheld,s1,positive,pending,reviewed,eval,keep\n"
    )
    rep = tmp_path / "report.json"
    fake_cv = SimpleNamespace(
        VideoCapture=lambda _: SimpleNamespace(isOpened=lambda: False, release=lambda: None)
    )
    summary = build_inventory_and_manifest(raw, man, rep, root=tmp_path, cv_module=fake_cv)
    assert summary["total_videos"] == 1
    assert summary["corrupted_or_unreadable"] == ["corrupt"]
    assert "https://example.org/v" in man.read_text()


def test_finalize_video_dataset_validation_and_freeze(tmp_path):
    import json

    from ml.scripts.finalize_video_dataset import validate_and_freeze

    man = tmp_path / "manifest.csv"
    ann = tmp_path / "ann.csv"
    inv = tmp_path / "inv.json"
    f_man = tmp_path / "frozen_man.csv"
    f_ann = tmp_path / "frozen_ann.csv"
    summary_p = tmp_path / "summary.json"
    (tmp_path / "ml/VIDEO_EVALUATION_PROTOCOL.md").parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "ml/VIDEO_EVALUATION_PROTOCOL.md").write_text("proto")
    (tmp_path / "ml/results/video_evaluation").mkdir(parents=True, exist_ok=True)
    (tmp_path / "ml/results/video_evaluation/experiment_configs.json").write_text("{}")

    inv.write_text(json.dumps({
        "videos": [
            {"video_id": "v1", "sha256": "s1", "decode_ok": True, "timestamps_reliable": True},
            {"video_id": "v2", "sha256": "s2", "decode_ok": True, "timestamps_reliable": True},
        ]
    }))
    man.write_text(
        "video_id,relative_path,source_url,creator,licence,redistribution_permission,sha256,duration_seconds,fps,resolution,species,lighting,camera_type,scene_group,category,annotation_status,review_status,split,notes\n"
        "v1,v1.mp4,https://pexels.com/1,Pexels,Pexels License,no_redistribution,s1,20.0,25,1920x1080,african_elephant,daylight,handheld,g1,positive,ai_assisted,ai_reviewed,eval,\n"
        "v2,v2.mp4,https://ytsave.to,unknown,unknown,unknown,s2,10.0,25,640x480,asian_elephant,night,trap,g2,positive,ai_assisted,excluded,excluded,no licence\n"
    )
    ann.write_text(
        "video_id,gt_event_id,start_seconds,end_seconds,species,elephant_count,visibility_notes,is_ignored,reviewer,review_status\n"
        "v1,v1_ev1,0.0,15.0,african_elephant,1,ok,false,ai,ai_assisted\n"
    )
    out = validate_and_freeze(man, ann, inv, f_man, f_ann, summary_p, root=tmp_path)
    assert out["eligible_videos"] == 1
    assert len(out["excluded_videos"]) == 1
    assert out["eligible_negative_duration_seconds"] == pytest.approx(5.0)

    # Negative video with active elephant interval must fail validation
    man.write_text(
        "video_id,relative_path,source_url,creator,licence,redistribution_permission,sha256,duration_seconds,fps,resolution,species,lighting,camera_type,scene_group,category,annotation_status,review_status,split,notes\n"
        "v1,v1.mp4,https://pexels.com/1,Pexels,Pexels License,no_redistribution,s1,20.0,25,1920x1080,none,daylight,handheld,g1,negative_empty,ai_assisted,ai_reviewed,eval,\n"
    )
    with pytest.raises(ValueError, match="Negative video v1 has active elephant interval"):
        validate_and_freeze(man, ann, inv, f_man, f_ann, summary_p, root=tmp_path)


def test_statistical_confidence_intervals():
    from ml.scripts.report_video_evaluation import (
        clopper_pearson_ci,
        poisson_exact_rate_ci,
        wilson_binomial_ci,
    )

    # 3/3 recall: Wilson [0.4385, 1.0] vs exact Clopper-Pearson [0.2924, 1.0] (0.025^(1/3))
    assert wilson_binomial_ci(3, 3) == (0.4385, 1.0)
    assert clopper_pearson_ci(3, 3) == (0.2924, 1.0)
    assert clopper_pearson_ci(0, 3) == (0.0, 0.7076)

    # Exact Poisson exposure-based 95% CI for 1 and 3 events in 101.142s (0.028095 hr)
    neg_hr = 101.142 / 3600.0
    lo1, hi1 = poisson_exact_rate_ci(1, neg_hr)
    lo3, hi3 = poisson_exact_rate_ci(3, neg_hr)
    assert lo1 == pytest.approx(0.9012, abs=1e-3)
    assert hi1 == pytest.approx(198.3144, abs=1e-2)
    assert lo3 == pytest.approx(22.0209, abs=1e-2)
    assert hi3 == pytest.approx(312.0497, abs=1e-2)
    assert poisson_exact_rate_ci(0, neg_hr)[0] == 0.0
