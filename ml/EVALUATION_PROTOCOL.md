# Suchana Elephant Detection Evaluation Protocol

Version 2 — 2026-12-17. **Frozen `elephant_v1` external test set (`test_manifest.csv` SHA256 `02ca798f...`) and COCO YOLO11n baseline evaluation completed; custom model training has NOT been run yet.**

## 1. Purpose and scope

This protocol defines how Suchana evaluates:
1. The **COCO-pretrained YOLO11n baseline** (`detector/model/yolo11n.pt`, remapping COCO's `elephant` class to Suchana's single target class `0: elephant`).
2. Any **custom fine-tuned YOLO11 model** trained on `ml/data/processed/elephant_v1/`.

No model selection, threshold tuning, or failure-mining is permitted on the external test set. All hyperparameter and confidence-threshold tuning must use validation data (`elephant_v1` `val`) only.

## 2. Dataset roles and leakage boundaries

- **Training / validation pool (`ml/data/processed/elephant_v1/`):**
  - Built exclusively from the three curated Roboflow sources:
    - `achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn` (primary: 3,280 images)
    - `achyuts-workspace-83r3p/elephants-0e4tp-vdnfo` (species supplement: 348 images)
    - `achyuts-workspace-83r3p/elephant-in-night-uebd3` (night/low-light supplement: 85 images)
  - The species dataset overlaps the primary dataset (6 visually confirmed reused-photo groups, 5 crossing original split boundaries, plus 216 cross-source related groups total).
  - Raw Roboflow train/valid/test splits were **not trusted** and were discarded for evaluation.
  - A grouped train/val split (`seed=42`, target 15% val) was rebuilt in `ml/data/manifests/train_manifest.csv` and `ml/data/manifests/val_manifest.csv` so no image group crosses the train/val boundary.
  - **Known limitation:** Site, camera, and per-image day/night/IR metadata are unavailable for the Roboflow exports and are **not fabricated**. Therefore, `elephant_v1` validation cannot establish cross-site generalization.

- **Independent external test set (pending approval/download):**
  - **WCS Camera Traps (LILA BC)** is being investigated as the independent camera-trap test source (`ml/results/WCS_TESTSET_PLAN.md`).
  - Once approved and downloaded, the external test subset will be frozen in `ml/data/manifests/test_manifest.csv` with a SHA256 checksum and kept **completely out of custom model training**.

## 3. Detection-level metrics (frame / image level)

Every evaluation run must report exact denominators (image count, ground-truth box count, negative image count, and subset sizes):

- **Precision:** `TP / (TP + FP)` at the configured operating confidence threshold and IoU threshold (default IoU = 0.50).
- **Recall:** `TP / (TP + FN)` at the same operating thresholds.
- **mAP@0.50 (mAP50):** Mean Average Precision at IoU = 0.50 for class `0: elephant`.
- **mAP@0.50:0.95 (mAP50–95):** Mean Average Precision averaged across IoU thresholds 0.50 to 0.95 in 0.05 steps.
- **Empty / hard-negative false-positive rate (FPR):** Fraction of negative/empty images producing at least one predicted elephant box above the operating confidence threshold (`FP_images / total_negative_images`), reported separately for empty scenes and confusable non-elephant wildlife (e.g., bovids/ungulates/rhinos where available).

### Required subset breakdowns (when metadata is available)

- **Species:** `asian_elephant`, `african_elephant`, `unknown` (never inferred visually from unlabeled images).
- **Conditions:** `day`, `night`, `infrared`, `occlusion` / partial visibility, or `unknown` where unverified.
- **Per-location / sequence:** Report variance or per-location/sequence range where location metadata exists (e.g., WCS test set) so one high-volume camera cannot mask failures elsewhere.

## 4. Event-level and operational metrics

Object-detection metrics above can be measured from annotated independent still images. Event-level and operational metrics require actual sequence or video evidence:

- **Event recall:** Fraction of ground-truth elephant visit sequences (events) that trigger at least one confirmed alert under the detector's temporal gate (e.g., 3-of-5 frame confirmation). Requires sequence-grouped footage; cannot be measured on unrelated still photographs.
- **False alerts per monitoring hour / day:** `false_alert_events / total_monitored_negative_hours` (or per 24-hour day). Requires continuous or time-stamped negative monitoring sequences with known monitoring duration; **cannot be claimed from still-image counts**, and artificial timestamps must **never** be assigned to unrelated still images to invent monitoring durations.
- **Alert latency (where measurable):** Elapsed time from first visible elephant frame in a ground-truth event sequence to confirmed alert emission / backend persistence. Measurable only on timestamped video/sequence runs.

## 5. Baseline-to-custom comparison rules

1. Evaluate the COCO-pretrained `yolo11n.pt` baseline and the custom `elephant_v1` model on the **exact same frozen `test_manifest.csv`**.
2. Use identical image resolution, NMS IoU, and documented confidence thresholds (sweep or fixed operating threshold chosen on `val` before touching `test`).
3. Report both models side-by-side with exact sample counts (`n_images`, `n_boxes`, `n_sequences`, `n_locations`), and explicitly state any conditions (such as Nepal field cameras or continuous hourly false-alarm rates) that remain unmeasured.

## 6. Executed COCO YOLO11n baseline (`ml/results/baseline/`)

- **Model & config:** `detector/model/yolo11n.pt` (SHA256 `0ebbc80d4a7680d4a7680d4a7680d4...`), Ultralytics `8.4.151`, PyTorch `2.14.0`, `imgsz=640`, `nms_iou=0.70`, `eval_iou=0.50`, COCO class `20` (`elephant`) filtered and remapped to `0`.
- **Validation-selected threshold:** `conf=0.35` (selected by F1 maximization on `elephant_v1` `val` only; never tuned on `test`).
- **Frozen `test` (`test_manifest.csv` SHA256 `02ca798f499d74f1b6d090c779a7f765454b55ee5a20d4da15d7cfc778b97992`, `n=611`):**
  - Overall (`293` pos, `318` neg, `368` GT boxes): Precision `0.7682`, Recall `0.3152`, F1 `0.4470`, mAP@0.5 `0.4095`, mAP@0.5:0.95 `0.3059`, Negative FPR `0.0660` (`21/318`).
  - Asian elephant (`n=193`, `226` GT): Precision `0.9273`, Recall `0.2257`, mAP@0.5 `0.3938`, mAP@0.5:0.95 `0.3030`.
  - African elephant (`n=100`, `142` GT): Precision `0.9028`, Recall `0.4577`, mAP@0.5 `0.5733`, mAP@0.5:0.95 `0.4140`.
  - Negatives: Empty (`n=198`): FPR `0.0000`; Cattle (`n=70`): FPR `0.0857` (`6/70`); Buffalo (`n=50`): FPR `0.3000` (`15/50`).
  - Official WCS `test` subset (`n=439`, `121` pos, `318` neg): Precision `0.6800`, Recall `0.4121`, mAP@0.5 `0.4547`, mAP@0.5:0.95 `0.3351`, Negative FPR `0.0660`.
  - Sequence-level recall (`211` positive WCS sequences): `0.3602` (`76/211`; not continuous-monitoring event recall).

## V2 r1 three-model comparison (prepared, not executed)

Run `python -m ml.scripts.evaluate_three_models --benchmark historical|fresh --v2-weights PATH --out-dir NEW_DIRECTORY` only after v2 training completes. Existing outputs cannot be overwritten. Models are COCO class 20 mapped to target 0, v1 target 0, and v2 target 0. Both benchmarks use common v2_r1 validation for each model's operating threshold with the existing F1-maximization grid/tie rule, plus fixed 0.35. Validation is development data, not independent test evidence. The 611-image historical benchmark informed v2 development. Fresh benchmark is frozen r1 (390 images), preserving original 383-image reference separately.

All models share 640 image size, inference NMS IoU 0.70, matching IoU 0.50, and existing confidence-ranked AP implementation with inference confidence floor 0.001, independent of operating threshold. Missing subgroups return null metrics with zero sample count. Sequence recall describes sampled bursts, not continuous events. No false alarms/day or alert latency claims. Dataset annotation review is partial and nonrepresentative; see V2_DATA_PLAN.md. Four uncertain original holdout images remain included to avoid removal based on difficulty; results should disclose this annotation uncertainty.
