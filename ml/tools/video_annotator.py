"""Lightweight local OpenCV video annotation helper for marking elephant event intervals."""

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


def append_annotation(out_path: Path, row: dict):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    exists = out_path.is_file() and out_path.stat().st_size > 0
    with out_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER)
        if not exists:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in HEADER})


def run_annotator(video_path: Path, video_id: str, out_path: Path, species: str, reviewer: str):
    import cv2

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    paused = False
    start_s: float | None = None
    is_ignored = False
    event_idx = 1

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
            status = f"{video_id} | t={cur_s:.2f}s | {'PAUSED' if paused else 'PLAY'} | start={start_s if start_s is not None else '-'} | ignored={is_ignored}"
            cv2.putText(display, status, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
            cv2.putText(
                display,
                "Space:pause A/D:-/+2s S:start E:end+save I:ignore Q:quit",
                (12, 56),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
            )
            cv2.imshow("Suchana Video Annotator", display)
            key = cv2.waitKey(max(1, int(1000 / fps)) if not paused else 30) & 0xFF
            if key == ord("q"):
                break
            if key == ord(" "):
                paused = not paused
            elif key in (ord("a"), ord("d")):
                delta = -2.0 if key == ord("a") else 2.0
                target_frame = max(0, min(total_frames - 1, int((cur_s + delta) * fps)))
                cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                ok, frame = cap.read()
            elif key == ord("s"):
                start_s = round(cur_s, 3)
            elif key == ord("i"):
                is_ignored = not is_ignored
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
                print(f"Saved {gt_id}: [{start_s}, {end_s}] ignored={is_ignored}")
                event_idx += 1
                start_s = None
    finally:
        cap.release()
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description="Lightweight local video event annotator.")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--video-id", required=True)
    parser.add_argument("--out", type=Path, default=Path("ml/data/video/annotations/event_annotations.csv"))
    parser.add_argument("--species", default="unknown")
    parser.add_argument("--reviewer", default="human")
    args = parser.parse_args()
    run_annotator(args.video, args.video_id, args.out, args.species, args.reviewer)


if __name__ == "__main__":
    main()
