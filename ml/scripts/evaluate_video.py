"""Reproducible continuous-video evaluation harness reusing deployed detector logic."""

import argparse
import csv
import hashlib
import json
import math
import statistics
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from detector.config import DetectorConfig
from detector.logic import ConfirmationWindow, EventGate
from detector.models import load_model
from detector.source import OpenCVSource


@dataclass(frozen=True)
class GroundTruthEvent:
    video_id: str
    gt_event_id: str
    start_seconds: float
    end_seconds: float
    species: str = "unknown"
    is_ignored: bool = False


@dataclass(frozen=True)
class PredictedEvent:
    video_id: str
    pred_event_id: str
    pred_time_seconds: float
    confidence: float
    inference_ms: float
    end_to_end_ms: float


def match_video_events(
    gt_events: list[GroundTruthEvent],
    predictions: list[PredictedEvent],
    video_duration_seconds: float,
    tail_tolerance_seconds: float = 5.0,
) -> dict:
    """One-to-one event matching per VIDEO_EVALUATION_PROTOCOL.md."""
    active_gt = sorted(
        [g for g in gt_events if not g.is_ignored], key=lambda g: (g.start_seconds, g.end_seconds)
    )
    ignored_gt = [g for g in gt_events if g.is_ignored]

    matched_gt_ids: set[str] = set()
    gt_rows = []
    pred_rows = []
    latencies: list[float] = []
    duplicate_alerts = 0
    ignored_predictions = 0
    false_alarms = 0

    for pred in sorted(predictions, key=lambda p: p.pred_time_seconds):
        t = pred.pred_time_seconds
        in_ignored = any(
            g.start_seconds <= t <= g.end_seconds + tail_tolerance_seconds for g in ignored_gt
        )
        matching_gt = next(
            (g for g in active_gt if g.start_seconds <= t <= g.end_seconds + tail_tolerance_seconds),
            None,
        )
        if matching_gt is not None:
            if matching_gt.gt_event_id not in matched_gt_ids:
                matched_gt_ids.add(matching_gt.gt_event_id)
                lat = max(0.0, t - matching_gt.start_seconds)
                latencies.append(lat)
                pred_rows.append(
                    {
                        **asdict(pred),
                        "outcome": "matched",
                        "matched_gt_event_id": matching_gt.gt_event_id,
                        "confirmation_latency_seconds": round(lat, 4),
                    }
                )
            else:
                duplicate_alerts += 1
                pred_rows.append(
                    {
                        **asdict(pred),
                        "outcome": "duplicate",
                        "matched_gt_event_id": matching_gt.gt_event_id,
                        "confirmation_latency_seconds": "",
                    }
                )
        elif in_ignored:
            ignored_predictions += 1
            pred_rows.append(
                {
                    **asdict(pred),
                    "outcome": "ignored",
                    "matched_gt_event_id": "",
                    "confirmation_latency_seconds": "",
                }
            )
        else:
            false_alarms += 1
            pred_rows.append(
                {
                    **asdict(pred),
                    "outcome": "false_alarm",
                    "matched_gt_event_id": "",
                    "confirmation_latency_seconds": "",
                }
            )

    for g in active_gt:
        matched = g.gt_event_id in matched_gt_ids
        gt_rows.append(
            {
                "video_id": g.video_id,
                "gt_event_id": g.gt_event_id,
                "start_seconds": g.start_seconds,
                "end_seconds": g.end_seconds,
                "species": g.species,
                "matched": matched,
            }
        )

    # Compute eligible negative monitoring duration (subtracting merged positive + ignored intervals)
    intervals = sorted((g.start_seconds, g.end_seconds) for g in gt_events)
    merged: list[list[float]] = []
    for s, e in intervals:
        s_clamped = max(0.0, s)
        e_clamped = min(video_duration_seconds, max(s_clamped, e))
        if not merged or s_clamped > merged[-1][1]:
            merged.append([s_clamped, e_clamped])
        else:
            merged[-1][1] = max(merged[-1][1], e_clamped)
    positive_or_ignored_s = sum(e - s for s, e in merged)
    negative_seconds = max(0.0, video_duration_seconds - positive_or_ignored_s)

    return {
        "gt_count": len(active_gt),
        "matched_count": len(matched_gt_ids),
        "missed_count": len(active_gt) - len(matched_gt_ids),
        "false_alarm_count": false_alarms,
        "duplicate_alert_count": duplicate_alerts,
        "ignored_prediction_count": ignored_predictions,
        "video_duration_seconds": video_duration_seconds,
        "negative_seconds": negative_seconds,
        "confirmation_latencies": latencies,
        "gt_rows": gt_rows,
        "pred_rows": pred_rows,
    }


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def summarize_latency(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "min": None, "median": None, "mean": None, "p90": None, "max": None}
    return {
        "n": len(values),
        "min": round(min(values), 4),
        "median": round(statistics.median(values), 4),
        "mean": round(statistics.fmean(values), 4),
        "p90": round(_percentile(values, 90.0), 4),
        "max": round(max(values), 4),
    }


def aggregate_metrics(video_outcomes: list[dict]) -> dict:
    gt_total = sum(v["gt_count"] for v in video_outcomes)
    matched = sum(v["matched_count"] for v in video_outcomes)
    missed = sum(v["missed_count"] for v in video_outcomes)
    fa = sum(v["false_alarm_count"] for v in video_outcomes)
    dups = sum(v["duplicate_alert_count"] for v in video_outcomes)
    ignored = sum(v["ignored_prediction_count"] for v in video_outcomes)
    total_s = sum(v["video_duration_seconds"] for v in video_outcomes)
    neg_s = sum(v["negative_seconds"] for v in video_outcomes)
    all_latencies = [lat for v in video_outcomes for lat in v["confirmation_latencies"]]

    recall = (matched / gt_total) if gt_total > 0 else None
    precision = (matched / (matched + fa)) if (matched + fa) > 0 else None
    f1 = (
        (2 * precision * recall / (precision + recall))
        if (precision is not None and recall is not None and (precision + recall) > 0)
        else None
    )
    fa_per_hour = (fa / (neg_s / 3600.0)) if neg_s > 0 else None

    return {
        "gt_events": gt_total,
        "confirmed_events": matched + fa + dups + ignored,
        "matched_events": matched,
        "missed_events": missed,
        "false_alarm_events": fa,
        "duplicate_alerts": dups,
        "ignored_predictions": ignored,
        "event_recall": round(recall, 4) if recall is not None else None,
        "event_precision": round(precision, 4) if precision is not None else None,
        "event_f1": round(f1, 4) if f1 is not None else None,
        "total_duration_seconds": round(total_s, 3),
        "eligible_negative_seconds": round(neg_s, 3),
        "false_alarms_per_hour": round(fa_per_hour, 4) if fa_per_hour is not None else None,
        "confirmation_latency_seconds": summarize_latency(all_latencies),
    }


def evaluate_single_video(
    *,
    video_id: str,
    video_path: Path,
    model,
    class_ids: list[int],
    config: DetectorConfig,
    realtime: bool = False,
    cv_module=None,
) -> tuple[list[PredictedEvent], dict]:
    """Run deployed detector confirmation + cooldown pipeline on one video."""
    vcfg = DetectorConfig(
        _env_file=None,
        detector_api_key=config.detector_api_key.get_secret_value(),
        source_type="video",
        video_path=str(video_path),
        video_loop=False,
        video_realtime=realtime,
        allow_video_alerts=False,
        model_profile="elephant_v2" if config.model_profile == "elephant_v1" else config.model_profile,
        confidence_threshold=config.confidence_threshold,
        alert_cooldown_seconds=config.alert_cooldown_seconds,
        confirmation_hits=config.confirmation_hits,
        confirmation_window=config.confirmation_window,
        observation_interval_seconds=config.observation_interval_seconds,
        confirmation_max_age_seconds=config.confirmation_max_age_seconds,
        show_preview=False,
    )
    source = OpenCVSource(vcfg, cv_module=cv_module)
    confirmation = ConfirmationWindow(
        vcfg.confirmation_hits,
        vcfg.confirmation_window,
        vcfg.confirmation_max_age_seconds,
        vcfg.observation_interval_seconds,
    )
    gate = EventGate()
    previous_capture = None
    next_obs = float("-inf")
    predictions: list[PredictedEvent] = []
    latency_rows: list[dict] = []
    frames_read = 0
    last_media_s = 0.0
    wall_start = time.monotonic()

    source.open()
    try:
        while True:
            acq_start = time.monotonic()
            res = source.read()
            if res.eof or not res.ok:
                break
            frames_read += 1
            obs_clock = res.observation_clock
            media_s = (res.media_ms / 1000.0) if res.media_ms is not None else obs_clock
            last_media_s = max(last_media_s, media_s)
            if obs_clock < next_obs:
                continue
            next_obs = obs_clock + vcfg.observation_interval_seconds

            frame_id = hashlib.sha256(res.frame.tobytes()).digest()
            if frame_id == previous_capture:
                confirmation.observe(frame_id, False, obs_clock, (vcfg.confidence_threshold, vcfg.alert_cooldown_seconds))
                continue
            previous_capture = frame_id

            inf_start = time.monotonic()
            results = model.predict(
                res.frame, classes=class_ids, conf=vcfg.confidence_threshold, imgsz=640, verbose=False
            )[0]
            inf_end = time.monotonic()
            inf_ms = (inf_end - inf_start) * 1000.0
            e2e_ms = (inf_end - acq_start) * 1000.0

            confs = [
                float(b.conf[0])
                for b in results.boxes
                if int(b.cls[0]) in class_ids and float(b.conf[0]) >= vcfg.confidence_threshold
            ]
            peak_conf = max(confs, default=0.0)
            confirmed = confirmation.observe(
                frame_id,
                bool(confs),
                obs_clock,
                (vcfg.confidence_threshold, vcfg.alert_cooldown_seconds),
            )
            latency_rows.append(
                {
                    "video_id": video_id,
                    "media_seconds": round(media_s, 4),
                    "inference_ms": round(inf_ms, 3),
                    "end_to_end_ms": round(e2e_ms, 3),
                    "confirmed": confirmed,
                }
            )
            if confirmed and gate.eligible(
                "elephant", peak_conf, vcfg.confidence_threshold, vcfg.alert_cooldown_seconds, obs_clock
            ):
                gate.mark(obs_clock)
                predictions.append(
                    PredictedEvent(
                        video_id=video_id,
                        pred_event_id=f"{video_id}_pred_{len(predictions) + 1:03d}",
                        pred_time_seconds=round(media_s, 4),
                        confidence=round(peak_conf, 4),
                        inference_ms=round(inf_ms, 3),
                        end_to_end_ms=round(e2e_ms, 3),
                    )
                )
    finally:
        source.release()

    wall_elapsed = max(1e-6, time.monotonic() - wall_start)
    return predictions, {
        "frames_read": frames_read,
        "inference_observations": len(latency_rows),
        "duration_seconds": last_media_s,
        "wall_seconds": round(wall_elapsed, 4),
        "processing_fps": round(frames_read / wall_elapsed, 3),
        "latency_rows": latency_rows,
    }


def load_eval_model(profile: str, cfg: DetectorConfig):
    if profile == "elephant_v1":
        from ultralytics import YOLO

        from detector.models import validate_classes

        v1_path = Path(__file__).resolve().parents[1] / "models/elephant_v1/weights/best.pt"
        expected_v1 = "3aa6e702e3c5ea248d7ea177f0cba2baffe0400350267ce92029ed75cd8d7bc6"
        actual = hashlib.sha256(v1_path.read_bytes()).hexdigest()
        if actual != expected_v1:
            raise ValueError(f"elephant_v1 checksum mismatch: {actual}")
        model = YOLO(str(v1_path))
        return model, validate_classes("elephant_v2", model.names), actual
    return load_model(cfg)


def main():
    parser = argparse.ArgumentParser(description="Evaluate Suchana detector on continuous video manifest.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--profile", choices=["elephant_v2", "elephant_v1", "coco"], default="elephant_v2")
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--hits", type=int, default=3)
    parser.add_argument("--window", type=int, default=5)
    parser.add_argument("--realtime", action="store_true")
    args = parser.parse_args()

    cfg = DetectorConfig(
        _env_file=None,
        detector_api_key="eval-" + "0" * 32,
        model_profile="elephant_v2" if args.profile == "elephant_v1" else args.profile,
        confidence_threshold=args.conf,
        confirmation_hits=args.hits,
        confirmation_window=args.window,
    )
    model, class_ids, sha = load_eval_model(args.profile, cfg)

    with args.manifest.open(newline="", encoding="utf-8") as f:
        videos = list(csv.DictReader(f))
    with args.annotations.open(newline="", encoding="utf-8") as f:
        ann_rows = list(csv.DictReader(f))

    gt_by_video: dict[str, list[GroundTruthEvent]] = {}
    for row in ann_rows:
        gt_by_video.setdefault(row["video_id"], []).append(
            GroundTruthEvent(
                video_id=row["video_id"],
                gt_event_id=row["gt_event_id"],
                start_seconds=float(row["start_seconds"]),
                end_seconds=float(row["end_seconds"]),
                species=row.get("species", "unknown"),
                is_ignored=row.get("is_ignored", "false").lower() == "true",
            )
        )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    outcomes = []
    strict_outcomes = []
    video_rows = []
    gt_rows = []
    pred_rows = []
    lat_rows = []

    for v in videos:
        if v.get("split") == "excluded":
            continue
        vid = v["video_id"]
        vpath = Path(v["relative_path"])
        preds, stats = evaluate_single_video(
            video_id=vid,
            video_path=vpath,
            model=model,
            class_ids=class_ids,
            config=cfg,
            realtime=args.realtime,
        )
        duration = float(v.get("duration_seconds") or stats["duration_seconds"])
        matched = match_video_events(gt_by_video.get(vid, []), preds, duration, tail_tolerance_seconds=5.0)
        strict_matched = match_video_events(gt_by_video.get(vid, []), preds, duration, tail_tolerance_seconds=0.0)
        outcomes.append(matched)
        strict_outcomes.append(strict_matched)
        video_rows.append(
            {
                "video_id": vid,
                "category": v.get("category", ""),
                "species": v.get("species", ""),
                "duration_seconds": duration,
                "frames_read": stats["frames_read"],
                "inference_observations": stats["inference_observations"],
                "wall_seconds": stats["wall_seconds"],
                "processing_fps": stats["processing_fps"],
                "gt_events": matched["gt_count"],
                "confirmed_events": len(preds),
                "matched_events": matched["matched_count"],
                "missed_events": matched["missed_count"],
                "false_alarms": matched["false_alarm_count"],
                "duplicate_alerts": matched["duplicate_alert_count"],
                "confirmation_latency_s": matched["confirmation_latencies"][0] if matched["confirmation_latencies"] else "",
            }
        )
        gt_rows.extend(matched["gt_rows"])
        pred_rows.extend(matched["pred_rows"])
        lat_rows.extend(stats["latency_rows"])

    summary = aggregate_metrics(outcomes)
    summary["strict_within_event_sensitivity"] = aggregate_metrics(strict_outcomes)
    (args.out_dir / "config.json").write_text(
        json.dumps(
            {
                "model_profile": args.profile,
                "model_sha256": sha,
                "confidence_threshold": args.conf,
                "realtime": args.realtime,
                "confirmation_hits": cfg.confirmation_hits,
                "confirmation_window": cfg.confirmation_window,
                "observation_interval_seconds": cfg.observation_interval_seconds,
                "confirmation_max_age_seconds": cfg.confirmation_max_age_seconds,
                "alert_cooldown_seconds": cfg.alert_cooldown_seconds,
            },
            indent=2,
        )
    )
    (args.out_dir / "summary_metrics.json").write_text(json.dumps(summary, indent=2))
    for fname, rows in (
        ("video_results.csv", video_rows),
        ("gt_event_results.csv", gt_rows),
        ("predicted_event_results.csv", pred_rows),
        ("latency_measurements.csv", lat_rows),
    ):
        if rows:
            with (args.out_dir / fname).open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)


if __name__ == "__main__":
    main()
