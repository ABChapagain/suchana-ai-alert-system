# WCS Camera Traps External Test-Set Investigation & Plan

Date: 2026-12-17. **Selected subset downloaded and verified (`611` images, `272.55 MB`); expanded Suchana external test set (`611` images) is kept distinct from the official WCS `test`-split subset (`439` images).**

## 1. Official source and licensing

- **Dataset:** Wildlife Conservation Society (WCS) Camera Traps on LILA BC
- **Official URL:** <https://lila.science/datasets/wcscameratraps>
- **Licence:** Community Data License Agreement — Permissive (CDLA-Permissive), as stated on the official LILA BC dataset page. Preserve supplied attribution and licence notices before academic use.
- **Metadata files inspected (no images downloaded):**
  - `wcs_specieslist.csv` (14,954 bytes, SHA256 `a182fc01be825e4bd5b5166b5cc6f257fdc707638fd6cb89d46280785d904358`)
  - `wcs_splits.json` (36,691 bytes, SHA256 `c5fda786e263ef536d338d70d9f1dade9e24998770dc97538de9eb008e825c8f`)
  - `wcs_camera_traps.json.zip` (45,284,440 bytes, SHA256 `bf5f1591fcb16c9fb7627e3cb6579fd791a9923a0ecee5d0e3d18097877a513d`)
  - `wcs_20220205_bboxes_with_classes.zip` (23,982,031 bytes, SHA256 `59f5e0b7774ea35a2fd250fbdb05d493a7738602aa1450ccfbaa8d7f5147b382`)
- **Sanitization note:** Official JSONs contained bare `NaN` in `"datetime"` fields (`5,846` occurrences in `wcs_camera_traps.json`, `982` in `wcs_20220205_bboxes_with_classes.json`), which were replaced with `null` in derived local copies (`ml/results/wcs_metadata_nan_audit.json`) while keeping original ZIPs unmodified.

## 2. Actual metadata findings (`1,369,991` total image records)

### Elephant categories and bounding-box completeness

Category mappings between `wcs_camera_traps.json` and `wcs_20220205_bboxes_with_classes.json` are consistent (`category_map_consistent = true`):

| Category name | Category ID | Species | Labelled images | Accessible (`corrupt=0`, non-`humans/`) | With valid image-level species bbox | Sequences (all / boxed) | Locations (all / boxed) | Countries |
|---|---:|---|---:|---:|---:|---:|---:|---|
| `elephas maximus` | `149` | Asian elephant | 325 | 325 | 193 | 175 / 117 | 78 / 71 | `idn` (325) |
| `loxodonta africana` | `90` | African elephant | 13,394 | 13,392 | 4,744 | 2,092 / 1,245 | 338 / 292 | `ken` (13,321), `tza` (73) |

**Annotation completeness note:** Only `193 / 325` (`59.4%`) of `elephas maximus` images and `4,744 / 13,392` (`35.4%`) of accessible `loxodonta africana` images have valid image-level (`sequence_level_annotation=false`, positive `w, h`) bounding boxes in `wcs_20220205_bboxes_with_classes.json`. Unboxed images cannot be used for object-detection mAP evaluation without separate box annotation.

### Official recommended split breakdown (`wcs_splits.json`: 2,507 train / 313 val / 314 test locations)

| Species | Official split | Labelled (images / seq / loc) | Boxed & accessible (images / seq / loc) |
|---|---|---:|---:|
| `elephas maximus` | `train` | 231 / 123 / 56 | 143 / 86 / 51 |
| `elephas maximus` | `val` | 15 / 9 / 5 | 9 / 7 / 5 |
| `elephas maximus` | `test` | **51 / 30 / 12** | **21 / 16 / 11** |
| `elephas maximus` | `unknown` | 28 / 13 / 5 | 20 / 8 / 4 |
| `loxodonta africana` | `train` | 11,139 / 1,688 / 256 | 3,886 / 1,012 / 221 |
| `loxodonta africana` | `val` | 1,287 / 168 / 32 | 403 / 95 / 29 |
| `loxodonta africana` | `test` | **633 / 150 / 29** | **302 / 94 / 27** |
| `loxodonta africana` | `unknown` | 335 / 87 / 22 | 153 / 44 / 15 |

### Negative, empty, and confusable wildlife pool (excluding elephants and `human`)

- **All accessible non-elephant/non-human images:** `1,193,695` images (`163,918` sequences, `3,774` locations)
- **Official `test` non-elephant/non-human images:** `65,764` images (`11,814` sequences, `314` locations)
- **Official `test` `empty` images:** `34,844` images (`5,132` sequences, `157` locations)
- **Official `test` confusable wildlife:**
  - `bos taurus` (cattle): `2,399` images (`304` sequences, `27` locations)
  - `syncerus caffer` (African buffalo): `185` images (`32` sequences, `10` locations)

### Timestamps, day/night/IR, and monitoring-duration limitations

- **Timestamps:** `datetime` is present on image records, but `5,846` records in `wcs_camera_traps.json` had `NaN` timestamps.
- **Day/night/IR metadata:** **Unavailable** in the WCS JSON schema (no day/night or infrared sensor attribute exists).
- **Monitoring duration limitation:** Camera-trap `seq_id` values are burst/trigger sequences inferred from timestamps, not continuous 24/7 video monitoring. **WCS metadata cannot establish continuous monitoring duration**, so false alarms per monitoring hour/day cannot be claimed from WCS still/burst frames.

## 3. Suitability assessment & proposed independent test subset

**Verdict:** WCS Camera Traps is **suitable** as an independent camera-trap detection test source (object-detection metrics: precision, recall, mAP@0.5, mAP@0.5:0.95, and negative false-positive rate), provided we restrict positives to verified image-level bounding boxes and keep the entire WCS subset **completely out of custom training**.

### Proposed external test subset (from official `test` split locations)

- **Elephant-positive target (~200–250 images):**
  - **Asian elephant (`elephas maximus`):** Include all **21** boxed, accessible images in the official `test` split (16 sequences, 11 locations in Indonesia). *(Optionally, if broader Asian representation is desired, up to 20 boxed images from the 4 `unknown`-split locations could be reviewed, keeping location-disjointness.)*
  - **African elephant (`loxodonta africana`):** Sample **~180–220** boxed, accessible images from the official `test` split (available: 302 images across 94 sequences and 27 locations in Kenya/Tanzania), stratifying across distinct locations and sequences rather than taking many frames from one burst.
- **Negative / non-elephant target (~300–400 images from official `test` split):**
  - **Empty scenes:** Sample **~200** `empty` images across distinct `test` locations/sequences (34,844 available).
  - **Confusable wildlife:** Sample **~100–150** images from `bos taurus` (2,399 available) and `syncerus caffer` (185 available) across distinct `test` locations/sequences.
- **Estimated download size:** ~500–650 JPEGs at typical camera-trap sizes (~150–400 KB/image) = **~75–260 MB** (avoiding the multi-terabyte full WCS download).
- **Leakage & freeze checks before evaluation:**
  1. Download only the selected `file_name` paths from `ml/results/wcs_elephant_candidates.csv` and selected `test` negatives into `ml/data/external/wcs_test/`.
  2. Verify zero SHA256 and perceptual-hash overlap with `ml/data/manifests/processed_manifest.csv` (`elephant_v1`).
  3. Freeze `ml/data/manifests/test_manifest.csv` with SHA256 checksums before running COCO baseline or custom evaluation.

## 4. Executed download & verification results (`ml/scripts/prepare_wcs_testset.py`, `seed=42`)

- **Selected:** `618` images (`193` `elephas maximus`, `100` `loxodonta africana`, `200` `empty`, `75` `bos taurus`, `50` `syncerus caffer`).
- **Downloaded & decoded:** `611` images (`285,794,545` bytes = `272.55 MB`); `7` failed HTTP fetches (`5` cattle, `2` empty).
- **Annotation QC & cross-dataset leakage:** `0` QC exclusions; `0` exact SHA256, `0` pixel SHA256, and `0` perceptual-hash (`dhash<=6 and ahash<=6`) matches against all `3,713` Roboflow `train`/`val` images.
- **Final frozen `test` split (`test_manifest.csv` SHA256 `02ca798f499d74f1b6d090c779a7f765454b55ee5a20d4da15d7cfc778b97992`):**
  - Expanded Suchana external test set: `611` images (`193` Asian elephant, `100` African elephant, `198` empty, `70` cattle, `50` buffalo) across `153` WCS locations and `509` sequences.
  - Official WCS `test`-split subset within it: `439` images (`21` Asian, `100` African, `198` empty, `70` cattle, `50` buffalo); remaining `172` Asian elephant images come from WCS `train` (`143`), `unknown` (`20`), and `val` (`9`) because **no WCS images are used in Suchana custom training**.
