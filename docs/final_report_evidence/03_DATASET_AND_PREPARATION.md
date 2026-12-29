# 03 — Dataset and Preparation

## Still-Image Datasets (`elephant_v1` and `elephant_v2_r1`)
- **Roboflow Sources (CC BY 4.0):** `elephant-detection-cxnt1-s0fqn` (`3,280` images), `elephants-0e4tp-vdnfo` (`348` images), `elephant-in-night-uebd3` (`85` images); total `3,713` raw images (`ml/results/DATASET_INSPECTION.md`).
- **WCS Camera Traps (LILA BC, CDLA-Permissive):** Used for disjoint external holdouts and `v2` wildlife hard negatives (`bos taurus`, `syncerus caffer`, `taurotragus oryx`, `oryx`, `rhino`, `empty`) (`ml/results/WCS_TESTSET_PLAN.md`, `ml/results/V2_DATA_PLAN.md`).
- **Leakage & Quality Fixes (`v1` -> `v2_r1`):**
  - Converted `65` polygon annotations to enclosing YOLO boxes; clipped `38` `<=0.1px` boundary overruns (`ml/scripts/curate_dataset.py`).
  - Subsampled `984`-frame broadcast sequence `1-in-8` (`123` kept, `861` excluded); quarantined `40` cross-split uncertain pairs (`ml/scripts/build_v2_dataset.py`).
  - Human review (`79` records) excluded `15` train/val images across `4` related groups, removed `1` mislabelled zebra image from holdout, and added `8` human-annotated WCS Asian elephant images (`ml/results/v2_r1/summary.json`).
  - **Frozen `elephant_v2_r1` counts:** `train=2,971` (`1,906` pos / `1,065` neg, `3,068` boxes), `val=697` (`498` pos / `199` neg, `1,226` boxes), `fresh test=390` (`107` pos / `283` neg, `141` boxes), plus `historical v1 test=611` (`293` pos / `318` neg). Zero location/sequence overlap across splits.

## Continuous-Video Exploratory Dataset (`ml/data/video/`)
- **Raw inventory:** `8` clips (`158.343s`), inspected via `ml/scripts/prepare_video_manifest.py`.
- **Eligible frozen set (`ml/data/video/manifests/video_manifest_frozen.csv`):** `7` Pexels clips (`138.743s` total, `34.913s` positive, `101.142s` negative, `2.688s` ignored black tail in `african_day_001`).
- **Excluded:** `asian_night_001.mp4` (`19.6s`, unresolved `app.ytsave.to` provenance/licence and compiled time-lapse cuts).
- **Annotations:** `3` GT events, `1` ignored interval, `ai_assisted_unverified` (`ml/data/video/annotations/event_annotations_frozen.csv`).
