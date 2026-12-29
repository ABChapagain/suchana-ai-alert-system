# 10 — Continuous-Video Evaluation

- **Protocol & Frozen Dataset:** `ml/VIDEO_EVALUATION_PROTOCOL.md`, `ml/data/video/manifests/video_manifest_frozen.csv` (`9a11193c...`), `ml/data/video/annotations/event_annotations_frozen.csv` (`2a5a435d...`). `7` eligible Pexels clips (`138.743s` total, `34.913s` positive, `101.142s` negative, `2.688s` ignored); `3` GT events (`ai_assisted_unverified`); `asian_night_001` excluded.
- **Offline Media-Time Results (`ml/results/video_evaluation/overall_comparison.csv`):**
  - **E1 (COCO `0.35`, `3/5`):** Matched `3/3`, Recall `1.0000` (Wilson `[0.4385, 1.0]`, Clopper-Pearson `[0.2924, 1.0]`), Precision `0.7500`, F1 `0.8571`, FA `1` (`wildlife_001`), FA/hr `35.59` (Exact Poisson 95% CI `[0.9011, 198.3144]`), Mean Latency `1.014s`.
  - **E2 (v1 `0.50`, `3/5`) & E3 (v1 `0.35`, `3/5`):** Matched `3/3`, Precision `0.5000`, F1 `0.6667`, FA `3` (`buffalo_001`, `cattle_001`, `wildlife_001`), FA/hr `106.78` (`[22.0207, 312.0581]`), Mean Latency `1.014s`.
  - **E4 (v2 `0.35`, `3/5`):** Matched `3/3`, Precision `0.5000`, F1 `0.6667`, FA `3` (`buffalo_001`, `empty_001` at `9.009s`, `wildlife_001`; `0` on `cattle_001`), FA/hr `106.78` (`[22.0207, 312.0581]`), Mean Latency `1.014s`.
  - **E5 (v2 `0.35`, `1/1`):** Identical counts to **E4** (`3/3` matched, `3` FA), `0.000s` confirmation latency.
- **Strict Matching Sensitivity (`0.0s` vs `5.0s`):** Identical across `E1`–`E5` (`strict_sensitivity_comparison.csv`).
- **Key Finding:** While `elephant_v2` improved the `390`-image holdout over COCO, it did **not** outperform COCO on this small `7`-clip exploratory video set (`3` vs `1` FA).
