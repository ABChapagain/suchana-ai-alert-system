"""Validate video manifest & annotations, then freeze exploratory video dataset."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_and_freeze(
    manifest_path: Path,
    annotations_path: Path,
    inventory_report_path: Path,
    frozen_manifest_path: Path,
    frozen_annotations_path: Path,
    summary_path: Path,
    *,
    root: Path = ROOT,
) -> dict:
    errors: list[str] = []
    with manifest_path.open(newline="", encoding="utf-8") as f:
        manifest_rows = list(csv.DictReader(f))
    with annotations_path.open(newline="", encoding="utf-8") as f:
        ann_rows = list(csv.DictReader(f))

    inv = json.loads(inventory_report_path.read_text(encoding="utf-8"))
    inv_by_id = {v["video_id"]: v for v in inv["videos"]}

    eligible_rows = []
    excluded_rows = []
    durations: dict[str, float] = {}

    for row in manifest_rows:
        vid = row["video_id"]
        dur = float(row["duration_seconds"])
        durations[vid] = dur
        inv_item = inv_by_id.get(vid)
        if not inv_item:
            errors.append(f"Manifest video missing from inventory: {vid}")
            continue
        if row["sha256"] != inv_item["sha256"]:
            errors.append(f"SHA256 mismatch for {vid}")
        if not inv_item["decode_ok"] or not inv_item["timestamps_reliable"]:
            errors.append(f"Decode or timestamp check failed for {vid}")

        if row.get("split") == "excluded":
            excluded_rows.append({"video_id": vid, "reason": row.get("notes") or row.get("review_status")})
            continue

        if row.get("licence") in ("", "unknown", "pending_review") or row.get("source_url") in ("", "pending_review"):
            errors.append(f"Eligible video {vid} lacks verified source_url or licence")
            continue
        eligible_rows.append(row)

    eligible_ids = {r["video_id"] for r in eligible_rows}
    seen_event_ids: set[str] = set()
    active_by_video: dict[str, list[tuple[float, float]]] = {}
    ignored_by_video: dict[str, list[tuple[float, float]]] = {}

    frozen_ann_rows = []
    for row in ann_rows:
        vid = row["video_id"]
        if vid not in eligible_ids:
            continue
        eid = row["gt_event_id"]
        if eid in seen_event_ids:
            errors.append(f"Duplicate gt_event_id: {eid}")
        seen_event_ids.add(eid)
        s = float(row["start_seconds"])
        e = float(row["end_seconds"])
        dur = durations[vid]
        if s < 0 or e <= s or e > dur + 0.05:
            errors.append(f"Invalid interval [{s}, {e}] for {eid} (duration={dur})")
        is_ign = row.get("is_ignored", "false").lower() == "true"
        if is_ign:
            ignored_by_video.setdefault(vid, []).append((s, e))
        else:
            for ps, pe in active_by_video.get(vid, []):
                if not (e <= ps or s >= pe):
                    errors.append(f"Overlapping active intervals in {vid}: [{ps},{pe}] vs [{s},{e}]")
            active_by_video.setdefault(vid, []).append((s, e))
        frozen_ann_rows.append(row)

    for r in eligible_rows:
        vid = r["video_id"]
        cat = r["category"]
        has_active = len(active_by_video.get(vid, [])) > 0
        if cat == "positive" and not has_active:
            errors.append(f"Positive video {vid} has no active elephant interval")
        if cat.startswith("negative") and has_active:
            errors.append(f"Negative video {vid} has active elephant interval")

    if errors:
        raise ValueError("Video dataset validation failed:\n" + "\n".join(errors))

    # Write frozen CSVs
    frozen_manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with frozen_manifest_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(eligible_rows)

    frozen_annotations_path.parent.mkdir(parents=True, exist_ok=True)
    with frozen_annotations_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ann_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(frozen_ann_rows)

    # Compute exploratory dataset statistics
    total_eligible_s = sum(float(r["duration_seconds"]) for r in eligible_rows)
    pos_or_ign_s = 0.0
    for r in eligible_rows:
        vid = r["video_id"]
        dur = float(r["duration_seconds"])
        ivs = sorted(active_by_video.get(vid, []) + ignored_by_video.get(vid, []))
        merged: list[list[float]] = []
        for s, e in ivs:
            sc, ec = max(0.0, s), min(dur, e)
            if not merged or sc > merged[-1][1]:
                merged.append([sc, ec])
            else:
                merged[-1][1] = max(merged[-1][1], ec)
        pos_or_ign_s += sum(e - s for s, e in merged)
    eligible_negative_s = max(0.0, total_eligible_s - pos_or_ign_s)

    summary = {
        "dataset_status": "frozen_limited_exploratory",
        "eligible_videos": len(eligible_rows),
        "excluded_videos": excluded_rows,
        "positive_videos": sum(1 for r in eligible_rows if r["category"] == "positive"),
        "negative_videos": sum(1 for r in eligible_rows if r["category"].startswith("negative")),
        "gt_elephant_events": sum(len(v) for v in active_by_video.values()),
        "ignored_intervals": sum(len(v) for v in ignored_by_video.values()),
        "total_eligible_duration_seconds": round(total_eligible_s, 3),
        "eligible_negative_duration_seconds": round(eligible_negative_s, 3),
        "annotation_review_status": "ai_assisted_unverified_by_human",
        "limitations": [
            "Small sample size (7 eligible videos; 1 excluded)",
            "Short total monitoring duration (138.743s eligible; 6 clips < 30s)",
            "Limited negative exposure (101.14s)",
            "No eligible low-light/IR footage after excluding ytsave-sourced asian_night_001",
            "AI-assisted annotations without independent human verification",
            "No representative Nepal field-monitoring footage",
        ],
        "checksums": {
            "video_manifest_frozen.csv": sha256_file(frozen_manifest_path),
            "event_annotations_frozen.csv": sha256_file(frozen_annotations_path),
            "VIDEO_EVALUATION_PROTOCOL.md": sha256_file(root / "ml/VIDEO_EVALUATION_PROTOCOL.md"),
            "experiment_configs.json": sha256_file(root / "ml/results/video_evaluation/experiment_configs.json"),
        },
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Validate and freeze exploratory video dataset.")
    parser.add_argument("--manifest", type=Path, default=ROOT / "ml/data/video/manifests/video_manifest.csv")
    parser.add_argument("--annotations", type=Path, default=ROOT / "ml/data/video/annotations/event_annotations.csv")
    parser.add_argument("--inventory", type=Path, default=ROOT / "ml/results/video_evaluation/video_inventory_report.json")
    parser.add_argument("--frozen-manifest", type=Path, default=ROOT / "ml/data/video/manifests/video_manifest_frozen.csv")
    parser.add_argument("--frozen-annotations", type=Path, default=ROOT / "ml/data/video/annotations/event_annotations_frozen.csv")
    parser.add_argument("--summary", type=Path, default=ROOT / "ml/results/video_evaluation/frozen_dataset_summary.json")
    args = parser.parse_args()
    summary = validate_and_freeze(
        args.manifest,
        args.annotations,
        args.inventory,
        args.frozen_manifest,
        args.frozen_annotations,
        args.summary,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
