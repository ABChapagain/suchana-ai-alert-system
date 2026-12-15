# Suchana elephant data plan

Version 1 — 2026-12-15. **Planning document; no training dataset has been acquired.**
The repository's image and label directories are empty. No custom weights, evaluation results or source permissions are implied by this plan.

## Goal

Train a custom single-class elephant detector for Suchana:

```text
0 elephant
```

The intended application is elephant monitoring relevant to Nepal, with particular attention to Asian elephants. COCO-pretrained YOLO11n is the baseline and initialization for fine-tuning, not a custom Suchana model. A resulting model is an academic prototype, not a guaranteed life-safety system.

## Candidate sources and acquisition decisions

These are candidates, not a list of downloaded data. Counts for the Suchana selection remain unknown until actual records are acquired and validated. Record the licence **of each selected asset**, not the licence of a website's text. Keep the original permission/licence evidence and attribution alongside acquisition records. Do not automatically download unclear-licence data.

| Source and URL | Licence / allowed academic use | Species and geography | Known source size / Suchana selection | Day, night, IR | Attribution and decision |
|---|---|---|---|---|---|
| Permission-based Nepal camera-trap partnership; candidate lead: [Nepal Tiger Trust Chitwan monitoring report](https://www.nepaltigertrust.org/files/Resources/Long%20Term%20Tiger%20Monitoring%20Report%202014-15%20NTT.pdf) | unknown; no training or redistribution permission established. Obtain written authorization from the rights holder covering ML use and intended publication. | Asian elephant target; Chitwan and buffer zone, Nepal. Verify species per record. | Eligible elephant images/videos: unknown; selected: none. The report is evidence of a potential source, not an acquired dataset. | Report includes an elephant photographed at night by an infrared camera trap. Availability of original sequences/day footage: unknown. | Attribution terms unknown; record owner/photographer and agreement. **Blocked pending permission and originals.** Do not extract report pictures as a training shortcut. |
| Project-owned recordings or recordings voluntarily provided by an authorized local camera operator; source URL `unknown` until an actual record exists | unknown until ownership and written permission are recorded; academic use only after clearance | Prioritize Asian elephants in Nepal; exact country/site from source records, not guesses | unknown; selected: none | Request day, night and IR with device metadata; none acquired | Record creator, permission reference and permitted sharing. Keep sensitive site coordinates private. No field collection is scheduled by this plan. |
| [Wikimedia Commons Elephas maximus category](https://commons.wikimedia.org/wiki/Category:Elephas_maximus), with [individual-file reuse rules](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) | Per-file licence varies; unknown until each file page is reviewed. Academic use subject to that file's licence conditions. No category-wide licence assumed. | Asian elephant candidates; country/site per file, otherwise unknown. Separate captive/zoo photographs from wild camera-trap data. | Eligible images/videos: unknown; selected: none | Per-file review; day/night/IR availability unknown for the proposed selection | Preserve author, file page, licence/version, licence URL, credit and modification notice as applicable. Candidate supplementary training images only; not evidence of field event performance. |
| [Snapshot Serengeti on LILA BC](https://lila.science/datasets/snapshot-serengeti) | Landing page identifies Community Data License Agreement, permissive variant. Academic research is a candidate permitted use subject to its linked terms; preserve the specific release's licence/notice before import. | African elephant candidates and non-elephant species; Serengeti, Tanzania. Confirm species metadata. | Source reports approximately 7.1 million images in 2.65 million sequences across all categories; these are **not elephant or Suchana counts**. Elephant selection: unknown; selected: none. | Determine day/night/IR from selected metadata and reviewed images; do not infer IR from monochrome alone | Cite Swanson et al. (2015), as requested by the source; preserve supplied notices. Supplementary diversity/negative candidate. Sequence-level species labels require frame-level review and bounding boxes. |

Source pages reviewed on 2026-12-15. A source listing does not approve every asset. If release terms cannot be retrieved or evidence is incomplete, keep the candidate on hold. Save the reviewed licence version and permission reference before acquisition. Do not contact organizations automatically or publish restricted recordings.

Avoid using COCO images in the final Suchana test set: the pretrained baseline may already have seen them. Other web photographs can also overlap pretrained data; record known overlap and uncertainty. Prefer independently collected, authorized Nepal camera sequences for a defensible target-domain test. Keep any supplementary web-photo evaluation clearly separate.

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

Planned manifest location: `ml/data/manifests/dataset_manifest.csv`. It will initially contain a header only, not fictitious example records. Actual summary counts will be generated from it in Phase 2. Existing images/labels stay in `ml/dataset/{images,labels}/{train,val,test}`.

## Leakage prevention and split policy

Split **before extracting training frames or augmentation**. Initial configurable target proportions are train 70%, validation 20%, test 10%, assigned by independent groups rather than individual images. Record chosen proportions, seed (initial proposal: 42), grouping policy and resulting actual proportions in the dataset release. Group constraints take precedence over hitting exact percentages.

Build groups using source-qualified site, camera, original video and encounter/session identifiers. Merge any groups linked through shared identities: an event filmed by two cameras must stay together. Put the whole connected group in one split. For the strict cross-site experiment, all cameras and events at one site remain together. Never scatter consecutive frames from one video or encounter across splits.

Use `val` as the on-disk and manifest spelling of validation, matching the existing YOLO layout. Every asset has exactly one of `train`, `val`, `test` after approval. Keep unapproved/unassigned items outside the released manifest.

An encounter is one continuous visit of one or more elephants at a camera, with a provisional new-event boundary after at least 30 minutes without an elephant. This is a dataset grouping rule, **not the detector's alert cooldown**. Source-defined sequence IDs and longer linked sessions must still remain together; do not break one video into independent train/test events. Document any changed event-gap rule before splitting.

If a site or camera is unknown, do not assign each image a fictional unique site. Group conservatively by known source/video/session; quarantine records whose independent origin cannot be established from the final cross-site test. If too few independent sites exist for three splits, acquire more sites or explicitly scope a separate within-site experiment. Never describe such an experiment as generalization to unseen sites.

Check exact file hashes across all splits, then review near-duplicates, resized/cropped versions and repeated web uploads. Keep all derivatives with their original. Augment training only. Similar frames share animals, backgrounds and lighting; random frame splitting makes test images nearly copies of training examples and inflates apparent performance.

Freeze a versioned test manifest and checksum before model tuning. Tune confidence, multi-frame confirmation and training settings on validation data only. Evaluate baseline and final custom model against the same untouched test assets. Any later retraining that uses test failures needs a new independent test release.

## Collection completion and evaluation handoff

Before training, publish actual summary counts, exclusions, permission status, species balance, conditions and independent groups per split. Check every imported file/label and leakage constraints. Empty or unreviewed datasets must fail training validation.

Phase 4 will define precision, recall, mAP50, mAP50–95, event recall and false alerts per monitoring hour, plus day/night/IR/occlusion subsets. Choose measurable acceptance targets before test evaluation and report denominators and uncertainty. Until those measurements exist, avoid “very accurate.”

Current blockers: approved Nepal/Asian elephant recordings, reviewed bounding boxes, independent sites/events and continuous negative footage have not been supplied. A data plan is progress toward model work; it is not training, weights or evaluation evidence.
