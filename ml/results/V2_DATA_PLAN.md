# Suchana `elephant_v2` Data Improvement & Holdout Plan

Date: 2026-12-17. **Planning & metadata audit prior to `elephant_v2` dataset assembly (no `v2` training run yet).**

## 1. Motivation from `elephant_v1` Evaluation

On the frozen `611`-image WCS external test set (`conf=0.35`):
- **COCO YOLO11n baseline:** Precision `0.7682`, Recall `0.3152`, mAP@0.5 `0.4095`, Cattle FPR `0.0857`, Buffalo FPR `0.3000`, Overall Negative FPR `0.0660`.
- **Custom `elephant_v1`:** Precision `0.4513`, Recall `0.3777`, mAP@0.5 `0.3144`, Cattle FPR `0.6714`, Buffalo FPR `0.6800`, Overall Negative FPR `0.3270` (while `all_elephants` mAP@0.5 improved from `0.4623` to `0.5394`).

Candidate hypotheses (not yet proven causes) are:
1. Roboflow `train`/`val` negatives (`558` images) are mostly indoor/human photos rather than wildlife/forest hard negatives (`cattle`, `buffalo`, `empty` camera traps).
2. `984` frames (`31.20%` of `v1` `train`) come from one broadcast video sequence (`g-064c4423ef2c3913`).
3. Training-domain mismatch between Roboflow web photos and WCS camera traps.

## 2. Remaining WCS Availability (Excluding Historical `v1` Test)

Historical `v1` test (`test_manifest.csv`, `611` images) spans **`153` WCS locations** and **`509` sequences**. Excluding all `153` locations and `509` sequences from `metadata.sqlite` leaves:

| Category | Total images | Sequences | Locations | Boxed images (seq / loc) |
|---|---:|---:|---:|---:|
| `elephas maximus` (Asian elephant) | `16` | `7` | `7` | **`0`** (`0 / 0`) |
| `loxodonta africana` (African elephant) | `12,759` | `1,942` | `309` | `4,442` (`1,151 / 265`) |
| `bos taurus` (cattle) | `19,809` | `2,194` | `353` | `5,472` (`1,317 / 325`) |
| `syncerus caffer` (African buffalo) | `5,108` | `643` | `140` | `1,536` (`389 / 113`) |
| `tragelaphus oryx` (common eland) | `3,254` | `624` | `157` | `1,170` (`326 / 109`) |
| `oryx beisa` (beisa oryx) | `1,070` | `231` | `84` | `458` (`142 / 70`) |
| `tragelaphus scriptus` (bushbuck) | `1,185` | `373` | `93` | `603` (`242 / 83`) |
| `kobus ellipsiprymnus` (waterbuck) | `529` | `162` | `69` | `286` (`103 / 52`) |
| `diceros bicornis` (black rhino) | `215` | `42` | `28` | `88` (`23 / 18`) |
| `ceratotherium simum` (white rhino) | `59` | `11` | `4` | `27` (`7 / 3`) |
| `empty` (all countries; `95,920` `idn`, `248,698` `ken`) | `556,615` | `81,793` | `2,099` | `0` |

## 3. Fresh Independent Holdout Reservation (Reserved BEFORE `v2` Train/Val)

Because `v1` test (`611` images) informed `v2` development, it is preserved unchanged as the **historical `v1` benchmark** and will not serve as the sole unseen confirmation set for `v2`.

We reserve a **fresh independent holdout** from remaining WCS locations (disjoint from all `153` `v1` test locations and from all `v2` train/val locations):
- **African elephant (`loxodonta africana`, boxed):** `~100` images (from WCS `val`-split locations, disjoint from `v2` train/val).
- **Empty scenes (`empty`):** `~150` images (split across `idn` Asian forest and `ken` savanna locations).
- **Cattle (`bos taurus`):** `~60` images.
- **Buffalo (`syncerus caffer`):** `~50` images.
- **Confusable wildlife (`tragelaphus oryx`, `diceros bicornis`):** `~30` images.

### Critical Asian-Elephant Holdout Blocker
- All `193` boxed WCS `elephas maximus` images were already used in the historical `v1` test set. Only **`16` unboxed `elephas maximus` images** (`7` sequences, `7` locations) remain in WCS.
- **Blocker:** A fresh WCS holdout therefore **cannot contain boxed Asian elephants** unless those `16` remaining WCS `elephas maximus` images are manually bounding-box annotated (or an external Asian-elephant camera-trap dataset is acquired). We do **not** invent bounding boxes.

## 4. `elephant_v2` Training & Validation Improvement Targets

Selected from remaining WCS locations strictly disjoint from both `v1` test and the reserved `v2` holdout (total downloads `<= 1,500`):
- **Hard negatives (`~750` images):** `250` `bos taurus` (cattle), `150` `syncerus caffer` (buffalo), `250` `empty` (`125` `idn` Asian forest + `125` `ken` savanna), `100` other confusable wildlife (`40` `tragelaphus oryx`, `30` `diceros bicornis`, `30` `oryx beisa`).
- **Camera-trap positives (`~150` images):** `150` boxed `loxodonta africana` across diverse `train` locations/sequences.
- **Roboflow `984`-frame broadcast sequence (`g-064c4423ef2c3913`):** Temporally/deterministically subsampled in `v2` `train` (e.g., `1` in every `8` sorted frames → `123` frames instead of `984`, reducing its share from `31.2%` to `~3.8%` without splitting the group).
- **50 cross-split uncertain Roboflow pairs:** Quarantine the `40` distinct `val` images involved in the `50` cross-split uncertain near-duplicate pairs from `v2` `val`.
- **Realistic `v2` validation set:** Include elephant positives (with existing `23` Roboflow Asian elephants), empty forest scenes, cattle, buffalo, and confusable wildlife, with all locations/sequences/groups isolated from `train` and `holdout`.

## Frozen human-review revision elephant_v2_r1 — 2026-12-19

Original datasets and manifests remain untouched. Revised manifests use v2_r1_ prefix; processed root is data/processed/elephant_v2_r1. Human decisions are snapshotted in results/v2_r1/human_review_snapshot.json.

30 pairs: 6 duplicates, 7 related, 17 unrelated (10 inherited), 0 uncertain. Excluded conflicting train/val location groups; train side takes precedence for exclusion in train/val conflicts. 3 train and 12 val images excluded. One original test image excluded only in revision: human reported zebra labelled elephant. Four ambiguous/unsure test images retained, not removed for difficulty.

8 Asian images with 8 human boxes across 5 locations/sequences added; 7 marked unsuitable excluded. Original pending labels preserved. Revision labels normalize an edge-rounding error without changing intended geometry (inward adjustment at approximately 1e-8). Human Annotated decisions establish recorded completeness, not independent expert relabelling.

WCS visual review: 44/1254 (39 Correct, 1 incorrect box, 3 ambiguous/unsuitable, 1 unsure); 1210 unreviewed. All reviewed WCS images were in the fresh holdout elephant-positive category. This is not representative sampling. Automated format checks pass; unreviewed labels rely on WCS source annotations. Completeness and negative correctness cannot be guaranteed. User accepts no further exhaustive review.

Missing Nepal camera-trap data, limited Asian coverage, unknown Roboflow provenance/capture conditions and IR metadata, and no continuous-monitoring evaluation remain limitations. Multiple dataset changes prevent attributing future changes exclusively to hard negatives. Academic prototype, not a validated standalone wildlife safety system.

Final split counts:
```json
{
  "train": {
    "images": 2971,
    "positive": 1906,
    "negative": 1065,
    "boxes": 3068,
    "species": {
      "unknown": 1491,
      "none": 1065,
      "african_elephant": 287,
      "asian_elephant": 128
    },
    "roles": {
      "roboflow_elephant": 1787,
      "roboflow_negative": 506,
      "african_elephant": 119,
      "buffalo": 109,
      "cattle": 178,
      "confusable_eland": 29,
      "confusable_oryx": 21,
      "confusable_rhino": 25,
      "empty": 197
    },
    "sources": {
      "achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn": 1928,
      "achyuts-workspace-83r3p/elephants-0e4tp-vdnfo": 296,
      "achyuts-workspace-83r3p/elephant-in-night-uebd3": 69,
      "lila/wcs-camera-traps": 678
    },
    "known_locations": 306,
    "known_sequences": 676
  },
  "val": {
    "images": 697,
    "positive": 498,
    "negative": 199,
    "boxes": 1226,
    "species": {
      "unknown": 415,
      "none": 199,
      "african_elephant": 60,
      "asian_elephant": 23
    },
    "roles": {
      "roboflow_elephant": 467,
      "roboflow_negative": 52,
      "african_elephant": 31,
      "buffalo": 33,
      "cattle": 48,
      "confusable_eland": 9,
      "confusable_oryx": 9,
      "confusable_rhino": 5,
      "empty": 43
    },
    "sources": {
      "achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn": 451,
      "achyuts-workspace-83r3p/elephants-0e4tp-vdnfo": 52,
      "achyuts-workspace-83r3p/elephant-in-night-uebd3": 16,
      "lila/wcs-camera-traps": 178
    },
    "known_locations": 75,
    "known_sequences": 178
  },
  "test": {
    "images": 390,
    "positive": 107,
    "negative": 283,
    "boxes": 141,
    "species": {
      "african_elephant": 99,
      "none": 283,
      "asian_elephant": 8
    },
    "roles": {
      "african_elephant": 99,
      "buffalo": 50,
      "cattle": 58,
      "confusable_eland": 26,
      "empty": 149,
      "asian_elephant": 8
    },
    "sources": {
      "lila/wcs-camera-traps": 390
    },
    "known_locations": 123,
    "known_sequences": 381
  }
}
```
