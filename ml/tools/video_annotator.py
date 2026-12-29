"""Beginner-friendly local OpenCV video annotation helper with resume, undo, and negative-review support."""

import argparse
import csv
from pathlib import Path

HEADER = [
    "video_id",
    "gt_event_id",
    "start_seconds",
    "end_seconds",
    "species",
    "elephant_count",
    "visibility_notes",
    "is_ignored",
    "reviewer",
    "review_status",
]


def load_annotations(out_path: Path) -> list[dict]:
    if not out_path.is_file():
        return []
    with out_path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_annotations(out_path: Path, rows: list[dict]):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in HEADER})


def append_annotation(out_path: Path, row: dict):
    rows = load_annotations(out_path)
    rows.append(row)
    write_annotations(out_path, rows)


def undo_last_annotation(out_path: Path, video_id: str) -> dict | None:
    rows = load_annotations(out_path)
    for idx in range(len(rows) - 1, -1, -1):
        if rows[idx].get("video_id") == video_id:
            removed = rows.pop(idx)
            write_annotations(out_path, rows)
            return removed
    return None


def update_manifest_status(manifest_path: Path, video_id: str, status: str):
    if not manifest_path or not manifest_path.is_file():
        return
    with manifest_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    for row in rows:
        if row.get("video_id") == video_id:
            row["annotation_status"] = status
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def pending_videos_from_manifest(manifest_path: Path) -> list[dict]:
    with manifest_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [
        r
        for r in rows
        if r.get("annotation_status", "pending") in ("pending", "in_progress", "")
    ]


def annotate_video(
    video_path: Path,
    video_id: str,
    out_path: Path,
    species: str,
    reviewer: str,
    manifest_path: Path | None = None,
    remaining_label: str = "",
) -> str:
    import cv2

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    paused = False
    start_s: float | None = None
    is_ignored = False

    existing = [r for r in load_annotations(out_path) if r.get("video_id") == video_id]
    event_idx = len(existing) + 1
    action = "quit"

    try:
        while True:
            if not paused:
                ok, frame = cap.read()
                if not ok:
                    paused = True
                    continue
            pos_ms = cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0
            cur_s = pos_ms / 1000.0
            display = frame.copy()
            status = (
                f"{video_id} {remaining_label} | t={cur_s:.2f}s | "
                f"{'PAUSED' if paused else 'PLAY'} | start={start_s if start_s is not None else '-'} | ignored={is_ignored}"
            )
            cv2.putText(display, status, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
            cv2.putText(
                display,
                "Space:pause A/D:-/+2s J/L:-/+0.5s S:start E:end+save I:ignore U:undo N:mark-negative X:next Q:quit",
                (12, 56),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (255, 255, 255),
                1,
            )
            cv2.imshow("Suchana Video Annotator", display)
            key = cv2.waitKey(max(1, int(1000 / fps)) if not paused else 30) & 0xFF
            if key == ord("q"):
                action = "quit"
                break
            if key == ord("x"):
                if manifest_path:
                    update_manifest_status(manifest_path, video_id, "annotated")
                action = "next"
                break
            if key == ord(" "):
                paused = not paused
            elif key in (ord("a"), ord("d"), ord("j"), ord("l")):
                delta = {ord("a"): -2.0, ord("d"): 2.0, ord("j"): -0.5, ord("l"): 0.5}[key]
                target_frame = max(0, min(total_frames - 1, int((cur_s + delta) * fps)))
                cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                ok, frame = cap.read()
            elif key == ord("s"):
                start_s = round(cur_s, 3)
            elif key == ord("i"):
                is_ignored = not is_ignored
            elif key == ord("u"):
                removed = undo_last_annotation(out_path, video_id)
                print(f"Undid: {removed['gt_event_id']}" if removed else "Nothing to undo for this video")
            elif key == ord("n"):
                if manifest_path:
                    update_manifest_status(manifest_path, video_id, "reviewed_negative")
                print(f"Confirmed reviewed negative: {video_id}")
                action = "next"
                break
            elif key == ord("e") and start_s is not None:
                end_s = round(max(cur_s, start_s), 3)
                gt_id = f"{video_id}_ev{event_idx:03d}"
                append_annotation(
                    out_path,
                    {
                        "video_id": video_id,
                        "gt_event_id": gt_id,
                        "start_seconds": start_s,
                        "end_seconds": end_s,
                        "species": species,
                        "elephant_count": "",
                        "visibility_notes": "",
                        "is_ignored": "true" if is_ignored else "false",
                        "reviewer": reviewer,
                        "review_status": "reviewed",
                    },
                )
                if manifest_path:
                    update_manifest_status(manifest_path, video_id, "in_progress")
                print(f"Saved {gt_id}: [{start_s}, {end_s}] ignored={is_ignored}")
                event_idx += 1
                start_s = None
    finally:
        cap.release()
        cv2.destroyAllWindows()
    return action


def main():
    parser = argparse.ArgumentParser(description="Lightweight local video event annotator.")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--video-id")
    parser.add_argument("--manifest", type=Path, help="Resume unannotated videos from video_manifest.csv")
    parser.add_argument("--out", type=Path, default=Path("ml/data/video/annotations/event_annotations.csv"))
    parser.add_argument("--species", default="unknown")
    parser.add_argument("--reviewer", default="human")
    args = parser.parse_args()

    if args.manifest:
        pending = pending_videos_from_manifest(args.manifest)
        print(f"Remaining videos to annotate: {len(pending)}")
        for idx, row in enumerate(pending, start=1):
            label = f"({idx}/{len(pending)})"
            res = annotate_video(
                Path(row["relative_path"]),
                row["video_id"],
                args.out,
                row.get("species", args.species),
                args.reviewer,
                manifest_path=args.manifest,
                remaining_label=label,
            )
            if res == "quit":
                break
        return

    if not args.video or not args.video_id:
        raise SystemExit("Provide either --manifest or both --video and --video-id")
    annotate_video(args.video, args.video_id, args.out, args.species, args.reviewer)


if __name__ == "__main__":
    main()
