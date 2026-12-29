"""Inspect raw evaluation videos, build/update video_manifest.csv, and report readiness."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
MANIFEST_HEADER = [
    "video_id",
    "relative_path",
    "source_url",
    "creator",
    "licence",
    "redistribution_permission",
    "sha256",
    "duration_seconds",
    "fps",
    "resolution",
    "species",
    "lighting",
    "camera_type",
    "scene_group",
    "category",
    "annotation_status",
    "review_status",
    "split",
    "notes",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _frame_dhash(frame, cv2) -> int:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | int(small[r, c] < small[r, c + 1])
    return bits


def inspect_video_file(path: Path, root: Path = ROOT, cv_module=None) -> dict:
    if cv_module is None:
        import cv2 as cv_module
    cv2 = cv_module

    rel = path.relative_to(root).as_posix()
    size_bytes = path.stat().st_size
    digest = sha256_file(path)

    cap = cv2.VideoCapture(str(path))
    if not cap or not cap.isOpened():
        if cap:
            cap.release()
        return {
            "filename": path.name,
            "video_id": path.stem,
            "relative_path": rel,
            "size_bytes": size_bytes,
            "sha256": digest,
            "decode_ok": False,
            "error": "Unable to open video stream",
            "duration_seconds": 0.0,
            "fps": 0.0,
            "resolution": "unknown",
            "frame_count": 0,
            "timestamps_reliable": False,
            "short_clip": True,
            "sample_hashes": [],
        }

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = (frame_count / fps) if (math.isfinite(fps) and fps > 0 and frame_count > 0) else 0.0

        ok, first = cap.read()
        if not ok or first is None:
            return {
                "filename": path.name,
                "video_id": path.stem,
                "relative_path": rel,
                "size_bytes": size_bytes,
                "sha256": digest,
                "decode_ok": False,
                "error": "Failed to decode first frame",
                "duration_seconds": round(duration, 3),
                "fps": round(fps, 3),
                "resolution": f"{width}x{height}" if width > 0 and height > 0 else "unknown",
                "frame_count": frame_count,
                "timestamps_reliable": False,
                "short_clip": True,
                "sample_hashes": [],
            }

        sample_hashes = [_frame_dhash(first, cv2)]
        timestamps_ms = [float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0)]

        # Sample mid and late frames to check seek/timestamp progression and near-duplicates
        for frac in (0.5, 0.9):
            if frame_count > 3:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int((frame_count - 1) * frac))
                ok_s, fr_s = cap.read()
                if ok_s and fr_s is not None:
                    sample_hashes.append(_frame_dhash(fr_s, cv2))
                    timestamps_ms.append(float(cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0))

        ts_reliable = (
            math.isfinite(fps)
            and 1.0 <= fps <= 240.0
            and len(timestamps_ms) >= 2
            and all(timestamps_ms[i] > timestamps_ms[i - 1] for i in range(1, len(timestamps_ms)))
        )

        return {
            "filename": path.name,
            "video_id": path.stem,
            "relative_path": rel,
            "size_bytes": size_bytes,
            "sha256": digest,
            "decode_ok": True,
            "error": None,
            "duration_seconds": round(duration, 3),
            "fps": round(fps, 3),
            "resolution": f"{width}x{height}" if width > 0 and height > 0 else "unknown",
            "frame_count": frame_count,
            "timestamps_reliable": ts_reliable,
            "short_clip": duration < 30.0,
            "sample_hashes": sample_hashes,
        }
    finally:
        cap.release()


def build_inventory_and_manifest(
    raw_dir: Path,
    manifest_path: Path,
    report_path: Path,
    root: Path = ROOT,
    cv_module=None,
) -> dict:
    existing_rows: dict[str, dict] = {}
    if manifest_path.is_file():
        with manifest_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing_rows[row["video_id"]] = row

    files = sorted(
        p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS
    )
    inspected = [inspect_video_file(p, root=root, cv_module=cv_module) for p in files]

    # Detect exact SHA256 duplicates and near-duplicate keyframe hashes
    by_sha: dict[str, list[str]] = {}
    for item in inspected:
        by_sha.setdefault(item["sha256"], []).append(item["video_id"])
    exact_dups = {sha: ids for sha, ids in by_sha.items() if len(ids) > 1}

    near_dups = []
    for i in range(len(inspected)):
        for j in range(i + 1, len(inspected)):
            a, b = inspected[i], inspected[j]
            if not a["sample_hashes"] or not b["sample_hashes"]:
                continue
            min_dist = min(
                (ha ^ hb).bit_count()
                for ha in a["sample_hashes"]
                for hb in b["sample_hashes"]
            )
            if min_dist <= 4:
                near_dups.append(
                    {
                        "video_a": a["video_id"],
                        "video_b": b["video_id"],
                        "min_dhash_distance": min_dist,
                    }
                )

    merged_rows = []
    missing_fields_by_video = {}
    for item in inspected:
        vid = item["video_id"]
        prev = existing_rows.get(vid, {})
        row = {
            "video_id": vid,
            "relative_path": item["relative_path"],
            "source_url": prev.get("source_url") or "pending_review",
            "creator": prev.get("creator") or "pending_review",
            "licence": prev.get("licence") or "pending_review",
            "redistribution_permission": prev.get("redistribution_permission") or "pending_review",
            "sha256": item["sha256"],
            "duration_seconds": item["duration_seconds"],
            "fps": item["fps"],
            "resolution": item["resolution"],
            "species": prev.get("species") or "pending_review",
            "lighting": prev.get("lighting") or "pending_review",
            "camera_type": prev.get("camera_type") or "pending_review",
            "scene_group": prev.get("scene_group") or "pending_review",
            "category": prev.get("category") or "pending_review",
            "annotation_status": prev.get("annotation_status") or "pending",
            "review_status": prev.get("review_status") or "pending_review",
            "split": prev.get("split") or "eval",
            "notes": prev.get("notes") or (
                "short_clip (<30s)" if item["short_clip"] else ""
            ),
        }
        merged_rows.append(row)
        missing = [
            k
            for k in (
                "source_url",
                "creator",
                "licence",
                "redistribution_permission",
                "species",
                "lighting",
                "camera_type",
                "scene_group",
                "category",
            )
            if row[k] == "pending_review"
        ]
        if missing:
            missing_fields_by_video[vid] = missing

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(merged_rows)

    summary = {
        "total_videos": len(inspected),
        "decoded_ok": sum(1 for x in inspected if x["decode_ok"]),
        "corrupted_or_unreadable": [x["video_id"] for x in inspected if not x["decode_ok"]],
        "short_clips_under_30s": [x["video_id"] for x in inspected if x["short_clip"]],
        "unreliable_timestamps": [x["video_id"] for x in inspected if not x["timestamps_reliable"]],
        "exact_duplicates": exact_dups,
        "near_duplicate_candidates": near_dups,
        "total_usable_duration_seconds": round(
            sum(x["duration_seconds"] for x in inspected if x["decode_ok"]), 3
        ),
        "missing_provenance_or_labels": missing_fields_by_video,
        "videos": [
            {k: v for k, v in x.items() if k != "sample_hashes"} for x in inspected
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Inspect raw videos and generate video_manifest.csv.")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "ml/data/video/raw")
    parser.add_argument("--manifest", type=Path, default=ROOT / "ml/data/video/manifests/video_manifest.csv")
    parser.add_argument("--report", type=Path, default=ROOT / "ml/results/video_evaluation/video_inventory_report.json")
    args = parser.parse_args()
    summary = build_inventory_and_manifest(args.raw_dir, args.manifest, args.report)
    print(
        f"Inspected {summary['total_videos']} videos: decoded={summary['decoded_ok']}, "
        f"duration={summary['total_usable_duration_seconds']}s, "
        f"short={summary['short_clips_under_30s']}, "
        f"unreliable_ts={summary['unreliable_timestamps']}"
    )


if __name__ == "__main__":
    main()
