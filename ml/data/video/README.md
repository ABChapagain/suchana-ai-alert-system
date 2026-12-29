# Video Evaluation Data & Annotation Guide

## Directory Layout
- `ml/data/video/raw/` — Local video files (Git-ignored; never commit raw videos).
- `ml/data/video/manifests/` — `video_manifest_template.csv` and your populated `video_manifest.csv`.
- `ml/data/video/annotations/` — `event_annotations_template.csv` and your populated `event_annotations.csv`.
- `ml/data/video/review/` — Optional local review notes/exports.

## Beginner-Friendly Annotation Steps
1. Place collected videos in `ml/data/video/raw/` and fill in `video_manifest.csv` (record `sha256` with `shasum -a 256 <file>`).
2. Run the lightweight local annotation helper:
   ```sh
   detector/.venv/bin/python -m ml.tools.video_annotator --video ml/data/video/raw/<clip>.mp4 --video-id <id> --out ml/data/video/annotations/event_annotations.csv
   ```
   Controls: `Space` play/pause, `A`/`D` seek -/+2s, `S` mark start, `E` mark end & save row, `I` toggle `is_ignored`, `Q` quit.
3. Review `event_annotations.csv` manually; never auto-import model predictions as ground truth.

## Exploratory Frozen Dataset (Phase 6B)
- `ml/data/video/manifests/video_manifest_frozen.csv` and `ml/data/video/annotations/event_annotations_frozen.csv` contain **7 eligible Pexels videos** (`138.743s` total, `101.142s` eligible negative exposure, `3` elephant events, `1` ignored black-tail interval).
- `asian_night_001.mp4` (`19.6s`) is **excluded** due to unresolved original licence/provenance (`app.ytsave.to`) and compiled scene cuts.
- Annotations are `ai_assisted_unverified` (visually inspected by Antigravity from timestamped contact sheets, independent of YOLO models). Treat Phase 6C results as a **limited exploratory evaluation**, not statistically robust field reliability.
