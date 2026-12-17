# Suchana elephant data plan

Version 4 — 2026-12-17. **Finalized `elephant_v1` dataset (`3,154` train / `559` val / `611` test) and completed COCO YOLO11n baseline evaluation; custom YOLO11n training has NOT been run yet.**
The originals remain untouched in `ml/incoming/`, `ml/data/raw/roboflow/`, and `ml/data/raw/wcs/`. No custom weights exist yet.

## Goal

Train a custom single-class elephant detector for Suchana:

```text
0 elephant
```

The intended application is elephant monitoring relevant to Nepal, with particular attention to Asian elephants. COCO-pretrained YOLO11n is the baseline and initialization for fine-tuning, not a custom Suchana model. A resulting model is an academic prototype, not a guaranteed life-safety system.

## Planned public sources

The project will use public datasets because the student has no access to elephant cameras. The three Roboflow exports below are **curated into the `elephant_v1` training/validation pool** (`ml/data/processed/elephant_v1/`). They are **training/validation sources only**, not an independent test set. WCS Camera Traps is being investigated via official metadata only (`ml/results/WCS_TESTSET_PLAN.md`) as an **independent external camera-trap test source**; no WCS images have been downloaded yet, and WCS will remain completely out of custom model training. Counts, species ratios and site information come from inspected assets and metadata, not project titles or website totals. Earlier Nepal partnership, project-owned footage, Commons and Serengeti candidates are not part of the current acquisition plan.

| Source / role | Status | Licence and academic use | Species / location | Conditions / counts | Attribution |
|---|---|---|---|---|---|
| [Elephant Detection — Roboflow Universe Projects](https://universe.roboflow.com/roboflow-universe-projects/elephant-detection-cxnt1), primary training/validation; source ID `achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn` | curated (`elephant_v1` train/val) | CC BY 4.0 in exported data.yaml and source page; academic reuse subject to its terms | Generic Elephant class; Asian/African representation, country and sites unknown | 3,280 images (2,789 train, 491 val, 0 quarantined); 65 polygon rows deterministically converted to enclosing YOLO boxes; day/night/IR unknown per image | Credit dataset creator/project, source URL, version and licence; retain export notices and record changes |
| [Elephants — Dikshita](https://universe.roboflow.com/dikshita/elephants-0e4tp), species supplement; source ID `achyuts-workspace-83r3p/elephants-0e4tp-vdnfo` | curated (`elephant_v1` train/val) | CC BY 4.0 in exported data.yaml and source page; academic reuse subject to its terms | Export labels identify 151 Asian and 197 African images; countries and sites unknown | 348 images (296 train, 52 val, 0 quarantined); 36 tiny out-of-bounds boxes (`<=0.0001` norm, `<=0.1` px) corrected; overlaps primary source | Credit Dikshita/project, source URL, version and licence; retain notices and record class remapping |
| [Elephant in night — Thai Elephant Dataset](https://universe.roboflow.com/thai-elephant-dataset/elephant-in-night), night supplement; source ID `achyuts-workspace-83r3p/elephant-in-night-uebd3` | curated (`elephant_v1` train/val) | CC BY 4.0 in exported data.yaml and source page; academic reuse subject to its terms | Elephant class; species, country and site unknown. Uploader name does not establish capture location. | 85 images (69 train, 16 val, 0 quarantined); 2 tiny out-of-bounds boxes corrected; low-light scenes, per-image day/night/IR not verified | Credit creator/project, source URL, version and licence; retain notices and record changes |
| [WCS Camera Traps — LILA BC](https://lila.science/datasets/wcscameratraps), independent external test candidate; source ID `lila/wcs-camera-traps` | metadata investigated; **no images downloaded** | Source page identifies Community Data License Agreement, permissive variant; preserve linked release terms before later academic use | `elephas maximus` and `loxodonta africana` identified in official metadata | Official metadata audited in `ml/results/WCS_TESTSET_PLAN.md`; proposed subset kept strictly out of training | Credit WCS and source release, preserve supplied attribution/licence notices |

Source pages checked on 2026-12-15: all three Roboflow pages display CC BY 4.0; Dikshita lists the two species classes. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) permits sharing/adaptation with appropriate credit, licence link and indication of changes. Keep source/export licence evidence with each acquisition. A public source listing is not an assertion that Suchana has already acquired or reviewed its data.

WCS sequence labels can apply to empty frames, and sequence IDs are inferred from timestamps; inspect frame annotations before using a selected subset. Its independence from the Roboflow collections must be checked, not assumed. No WCS images or metadata archive are to be downloaded in this batch.

On later import, preserve original class IDs/names in provenance and map verified elephant classes to Suchana class `0 elephant`. Retain Asian/African metadata from reviewed annotations; an image with both is `mixed`. Generic elephant labels remain species=`unknown`. Preserve original ZIP, version, licence/readme, class mapping, original split and preprocessing/augmentation details. Do not trust the supplied train/valid/test split as leakage-free; convert `valid` to `val` only during audited preparation.

Do not use website/model-page scores as Suchana measurements. Web datasets may overlap COCO or each other; check duplicate and provenance evidence and document remaining uncertainty. Public-image evaluation cannot establish performance at Nepali field sites or event recall/false alarms per hour without suitable independently labelled sequences and monitoring duration.

## Actual export identity and preservation

Original filenames are misleading: `roboflow_elephant_asian_african.zip` contains the generic Elephant Detection source; `roboflow_elephant_main.zip` contains the Asian/African-labelled source. Keep those filenames unchanged. Export metadata identifies version 1 forks in workspace `achyuts-workspace-83r3p`:

| Original ZIP in ml/incoming | Raw folder under ml/data/raw/roboflow | Export project / actual manifest source |
|---|---|---|
| roboflow_elephant_asian_african.zip | elephant_main | achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn |
| roboflow_elephant_main.zip | asian_african | achyuts-workspace-83r3p/elephants-0e4tp-vdnfo |
| roboflow_elephant_night.zip | night | achyuts-workspace-83r3p/elephant-in-night-uebd3 |

`source_url` records the actual exported fork URL; `upstream_source_url` records the corresponding planned public project. Preserve both identities, exported CC BY 4.0 metadata and attribution. ZIP checksums and byte-for-byte extraction verification are in `results/integrity_report.json`. Raw files are never edited. The first two ZIPs repeat identical data.yaml entries; these were verified equal and extracted once. They are not image duplicates.

See [inspection and split recommendation](results/DATASET_INSPECTION.md) before any normalization. The generic export has 65 polygon-shaped rows in 30 label files mixed with boxes; the species export has 36 boxes extending outside the image, and the night source has two. No labels have been converted or clipped. All sources contain data.yaml and Roboflow metadata and claim YOLOv11 export format. Readiness is blocked by these issues and unresolved overlap.

## Data diversity and species balance

Maintain a coverage checklist for both positive and negative data. Capture actual counts by split, source, species, site and condition from the manifest; never infer a balanced dataset from a target quota.

- Asian elephants are the primary collection target. Record `asian_elephant`, `african_elephant`, `mixed`, `none` or `unknown` separately from the single detector class. Do not guess species from country alone.
- Aim for Asian elephant events to be the majority of positive training events; African data is supplementary. This is a collection objective, not an achieved ratio. Report both image counts and independent-event counts so long African sequences cannot hide imbalance. If Asian data is insufficient, document that gap and withhold Nepal-specific accuracy claims.
- Cover daylight, nighttime and infrared separately; IR is a sensor attribute, not a synonym for night. Keep unknown metadata explicit.
- Include shadows, rain/fog where available, heavy vegetation, partial occlusion, distant/small elephants, close elephants, single animals, groups and different camera heights/angles.
- Record blur, backlighting, captive/wild context and camera placement where known. Do not manufacture missing conditions through augmentation and count them as real coverage.
- Prioritize independent encounters and sites over thousands of near-identical frames. Retain whole original sequences for event evaluation, including empty intervals.

## Hard negatives

Plan reviewed negative frames/sequences containing buffalo, cattle, rhinos, humans, vehicles, rocks, tree trunks, dense/moving vegetation, empty forest and low-light scenes. Include headlights, shadows and weather when available. Record specific negative categories in metadata rather than labelling every empty frame simply as forest.

A negative must be reviewed for **all** visible elephants, including distant or partly obscured ones. An image with a buffalo and an elephant is positive. Use an empty YOLO label file only for a reviewed negative; missing annotation is not a negative label. An ambiguous frame remains quarantined for review. Human-containing images require source permission and privacy handling before use/publication.

Reserve representative uninterrupted negative monitoring footage for false-alarm-rate measurement. A collection of selected still photographs cannot establish false alarms per monitoring hour. Mine additional hard negatives from training/validation footage only; never recycle test failures into the same experiment's training data.

## Annotation and provenance

1. Register the source, exact asset URL or permission reference, owner, licence/version, acquisition date and allowed uses before importing an asset. Keep unclear permissions outside the training dataset.
2. Assign stable source/site/camera/video/event IDs, preserve original timestamps and calculate an original-file SHA256. Record missing metadata as `unknown`.
3. Annotate every visible elephant with a tight box around visible extent, class `0`; do not invent occluded body boundaries. Have a second reviewer check a documented sample and every ambiguous frame. Record corrections and exclusions.
4. Export YOLO `0 x_center y_center width height` with coordinates normalized to [0,1], positive width/height and boxes fully inside the image. Negatives have empty label files. Preserve original annotations and conversion details.
5. Keep one manifest row per image/extracted frame. Add source-video ID, timestamp/frame index, original hash, annotation review status and permission reference to the suggested manifest fields. A separate attribution ledger can hold long licence text and photographer credits.
6. Retain a sequence ledger with video duration, readable monitoring intervals, ground-truth event start/end and condition. Frame counts are not monitoring hours. Do not replace inaccessible intervals with assumed negative time.

Manifest location: `ml/data/manifests/dataset_manifest.csv`. It contains actual raw inventory records. Original labels and splits are preserved; proposed target_class does not modify raw annotations. Final assignments remain unknown. The summary script calculates actual counts from it. Existing images/labels stay in `ml/dataset/{images,labels}/{train,val,test}`.

## Leakage prevention and split policy

Split **before extracting training frames or augmentation**. Initial configurable target proportions are train 70%, validation 20%, test 10%, assigned by independent groups rather than individual images. Record chosen proportions, seed (initial proposal: 42), grouping policy and resulting actual proportions in the dataset release. Group constraints take precedence over hitting exact percentages.

Build groups using source-qualified site, camera, original video and encounter/session identifiers. Merge any groups linked through shared identities: an event filmed by two cameras must stay together. Put the whole connected group in one split. For the strict cross-site experiment, all cameras and events at one site remain together. Never scatter consecutive frames from one video or encounter across splits.

Use `val` as the on-disk and manifest spelling of validation, matching the existing YOLO layout. Every asset has exactly one of `train`, `val`, `test` after approval. Keep unapproved/unassigned items outside the released manifest.

An encounter is one continuous visit of one or more elephants at a camera, with a provisional new-event boundary after at least 30 minutes without an elephant. This is a dataset grouping rule, **not the detector's alert cooldown**. Source-defined sequence IDs and longer linked sessions must still remain together; do not break one video into independent train/test events. Document any changed event-gap rule before splitting.

If site metadata is unavailable, use an optional source_group backed by actual provenance (original capture collection/video/session), never an arbitrary image or split ID. Keep that source-qualified group in one split. If any unknown-site row has no known source_group, conservatively keep the entire source in one split, including its known-site rows. If both site and source are unknown, validation rejects the record because source isolation cannot be checked. Versions of one Roboflow project use the same stable source ID; version belongs in provenance, not a new source namespace. Without defensible groups, a single ZIP cannot be randomly divided into three splits and claimed independent. Retain it as one group, add independent groups later, or document an unready dataset. This is source-held-out evaluation, not evidence of generalization to unseen Nepal sites.

Check exact file hashes across all splits, then review near-duplicates, resized/cropped versions and repeated web uploads. Keep all derivatives with their original. Augment training only. Similar frames share animals, backgrounds and lighting; random frame splitting makes test images nearly copies of training examples and inflates apparent performance.

Freeze a versioned test manifest and checksum before model tuning. Tune confidence, multi-frame confirmation and training settings on validation data only. Evaluate baseline and final custom model against the same untouched test assets. Any later retraining that uses test failures needs a new independent test release.

## Collection completion and evaluation handoff

Before training, publish actual summary counts, exclusions, permission status, species balance, conditions and independent groups per split. Check every imported file/label and leakage constraints. Empty or unreviewed datasets must fail training validation.

Phase 4 will define precision, recall, mAP50, mAP50–95, event recall and false alerts per monitoring hour, plus day/night/IR/occlusion subsets. Choose measurable acceptance targets before test evaluation and report denominators and uncertainty. Until those measurements exist, avoid “very accurate.”

Current status and disclosures:
- **`elephant_v1` finalized (`4,324` images total, `validate_dataset.py` 3-split validation: `0` issues):**
  - `train`: `3,154` Roboflow images (`2,789` primary, `296` species, `69` night; `506` empty-label negatives).
  - `val`: `559` Roboflow images (`491` primary, `52` species, `16` night; `52` empty-label negatives).
  - `test`: `611` independent WCS Camera Traps images (`193` Asian elephant, `100` African elephant, `198` empty, `70` cattle, `50` buffalo; `153` locations, `509` sequences; `0` overlap with Roboflow).
  - Roboflow grouping (`seed=42`) uses `dHash<=6`, `aHash<=6`, and `RGB MAE<=12/255` (`2,016` groups, `0` cross-split groups, `50` low-similarity uncertain pairs crossing `train`/`val`). Note: visual QC of the `558` Roboflow empty-label negatives showed mostly indoor/human/non-wildlife background images rather than verified camera-trap forest negatives.
- **Explicit disclosures and remaining limitations:**
  - No Nepal-specific camera-trap images have been obtained.
  - WCS Asian-elephant images (`elephas maximus`, `193`) are from Indonesia (`idn`), not Nepal.
  - Roboflow site/camera/event metadata are unavailable and not fabricated; site-level leakage cannot be ruled out for unknown Roboflow provenance.
  - Per-image day/night/IR attributes are unavailable; IR performance has not been established.
  - Continuous monitoring durations are unavailable; event recall, alert latency, and false alarms per monitoring hour/day remain pending recorded video.
  - **The custom YOLO11n model has not yet been trained.**
