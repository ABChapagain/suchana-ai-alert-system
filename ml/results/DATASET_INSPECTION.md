# Roboflow dataset inspection and proposed merge/split strategy

Completed 2026-12-16, Asia/Kathmandu. This is a raw inventory and data-quality audit, not model evaluation. No training, baseline inference, annotation normalization, duplicate deletion or final merged dataset creation occurred.

## Identity and preservation

The original ZIPs remain unchanged in `ml/incoming/`. **The main and asian_african filenames are swapped relative to their contents.** Dataset identity below follows exported metadata rather than the ZIP name.

| Dataset | Original ZIP filename | Separate raw directory under ml/data/raw/roboflow |
|---|---|---|
| Elephant Detection (generic Elephant class) | roboflow_elephant_asian_african.zip | elephant_main/ |
| Elephants (Asian/African classes) | roboflow_elephant_main.zip | asian_african/ |
| Elephant in night | roboflow_elephant_night.zip | night/ |

All three contain data.yaml, a Roboflow workspace/project/version block and README.roboflow.txt. Each README says YOLOv11 export; all data.yaml files state CC BY 4.0. Actual exported fork URLs and planned public upstream URLs are recorded separately in the manifest and source_inspection.json. Original ZIP SHA256 values and independent verification that every extracted member matches its archive are in [integrity_report.json](integrity_report.json). The first two archives contain three identical entries named data.yaml each; these are preserved in the ZIP and extracted once after equality verification. No raw file was edited.

## Required comparison

Annotations below are **nonblank label rows**, including rows that fail detection-box validation. Species counts are images with explicit source species labels, not a count of individual elephants. Near-duplicate numbers are candidate pairs involving the source, including pairs with another source; do not sum them across rows.

| Dataset | ZIP filename | Images | Annotations | Classes | Licence | Species information | Day/night information | IR/thermal information | Exact duplicates | Near duplicates | Split leakage risk | Recommended role |
|---|---|---:|---:|---|---|---|---|---|---:|---:|---|---|
| Elephant Detection | roboflow_elephant_asian_african.zip | 3,280 | 4,478 | Elephant | CC BY 4.0, exported | No species labels; 2,728 positive-labelled images have unknown species | Unknown per image; sampled images include outdoor and indoor scenes | Unknown | 0 | 37,207 candidate pairs | High: related sequences cross splits; cross-source photo reuse confirmed | Primary training candidate plus reviewed empty-label negatives, after curation |
| Elephants | roboflow_elephant_main.zip | 348 | 397 | African Elephant; Asian Elephant | CC BY 4.0, exported | 197 African-labelled and 151 Asian-labelled images; 228 African and 169 Asian annotation rows | Unknown per image; sampled photographs include varied conditions | Unknown | 0 | 299 candidate pairs | High: shares photographs with primary source across original splits | Species supplement; unsuitable as an independent test source as-is |
| Elephant in night | roboflow_elephant_night.zip | 85 | 162 | Elephant | CC BY 4.0, exported | 79 positive-labelled images: species unknown | Night-oriented source; sampled images show low-light scenes, but per-image time_of_day remains unknown | Monochrome samples exist; IR and thermal type not verified | 0 | 346 candidate pairs | All images are train; repeated frames from two filename-derived video families | Night-condition candidate, retained by whole clip/source; possible separate stress test after review |

Exact duplicates: none under either image-byte SHA256 or decoded RGB pixel/dimension hashing, within or across the sources. This does **not** mean the sources contain independent photographs: six visually reviewed cross-source pairs show the same photographs with different encodings/rendering.

## Original source summaries

| Dataset | Original train | Original valid | Original test | Positive-labelled images | Empty-label images | Label rows | Unknown per-image time/IR |
|---|---:|---:|---:|---:|---:|---:|---|
| Elephant Detection | 2,295 | 656 | 329 | 2,728 | 552 | 4,478 | 3,280 / 3,280 |
| Elephants | 244 | 69 | 35 | 348 | 0 | 397 | 348 / 348 |
| Elephant in night | 85 | 0 | 0 | 79 | 6 | 162 | 85 / 85 |
| Total | 2,624 | 725 | 364 | 3,155 | 558 | 5,037 | 3,713 / 3,713 |

All site, camera, event, country, condition, thermal and per-image day/night/IR values remain unknown. Species is unknown for 2,807 positive-labelled images; empty-label images use species=none. These are imported label facts, not independently verified absence/presence or zoological identifications. Empty-label images require review before they become approved hard negatives.

The manifest stores raw original_class and original_class_ids, a proposed target_class, original_split, and final_split=unknown. It does not rewrite African/Asian class IDs. Aggregate train/validation/test counts in dataset_summary.json are zero because they refer to **final** assignments; unassigned_count is 3,713. Source summaries in source_inspection.json preserve original split counts and were computed from manifest records.

## Label validation findings

Each raw source was run through validate_dataset.py with `--layout roboflow`, both files-only and source-filtered manifest modes. Full machine-readable failures are under [validation/](validation/); each run exits 1 to report the issues. These dataset-readiness failures are intentional findings, not suppressed software-test failures.

| Source | Detection-box findings | Files-only issues | Manifest-mode issues |
|---|---|---:|---:|
| Elephant Detection | 65 polygon-shaped rows in 30 label files mixed with 4,413 ordinary boxes | 65 | 3,016 |
| Elephants | 36 out-of-image boxes in 36 label files; 397 box rows total | 36 | 349 |
| Elephant in night | 2 out-of-image boxes in 2 label files; no validation/test images | 4 | 4 |

No missing image/label pairs, orphan labels, invalid class IDs, nonfinite coordinates, coordinate components outside [0,1], or zero/negative box dimensions were found in these exports. A box can have all four normalized components in [0,1] while its edges extend beyond the image; those are the 38 box-boundary findings above. The polygon rows are incompatible with the five-column detection format, rather than a claim that the source polygons themselves are invalid segmentation annotations. Per-row values and reasons are preserved in source_inspection.json's annotation_audit.

Manifest mode adds conservative source-isolation failures because site/group metadata is absent but the original generic/species sources span multiple splits. This is a failed independence check, not thousands of confirmed duplicate images. The night source stays in one original split, so it has no such cross-split failure. No annotations were clipped, converted or removed merely to make the validator pass.

## Duplicate and augmentation evidence

- [duplicate_report.json](duplicate_report.json): all 3,713 images compared by SHA256 bytes and RGB pixel identity; zero duplicate groups in both checks.
- [near_duplicate_report.json](near_duplicate_report.json) and [near_duplicate_pairs.csv](near_duplicate_pairs.csv): 37,563 candidate pairs overall, 289 across sources, 17,220 across original split names. The 64-bit dHash and average hash each require distance at most 6. Comparison includes original, horizontal mirror, central 80% crop and mirrored crop. Resize and moderate brightness changes are tolerated. Arbitrary crops are not exhaustively searched; false positives/negatives remain possible.
- [near_duplicate_review_sample.json](near_duplicate_review_sample.json): six lowest-distance cross-source pairs, with no repeated images, were visually checked. All six show matching photographs between the generic and species sources. Five span different original splits: four test/train and one test/valid. One is test/test. This confirms reuse and concrete leakage risk when combining the supplied splits. Other candidate pairs are not automatically confirmed.
- [filename_leakage_report.json](filename_leakage_report.json): 48 repeated pre-`.rf.` basename families in the generic source; 25 cross split boundaries. Generic names such as `10_jpg` can collide, so these are hypotheses. Six video-like filename families in the generic source cross splits. The night source has two filename-derived sequence families (16 and 69 images), both entirely in train. These are not fabricated event/camera IDs.
- All three export READMEs explicitly say no augmentation was applied during export. `.rf.` alone is a Roboflow export marker, not evidence that augmentation occurred. Previous upstream augmentation is unknown. Matching/nearby source photographs and sequential video frames exist, but their origin as generated augmentations is not established. Do not call all 37,563 candidate pairs augmented images.

The visually sampled primary data includes repeated broadcast video frames and indoor scenes among negatives. The night samples include monochrome forest footage and colour broadcast footage in low light. No per-image metadata was filled from a source title, uploader name or small visual sample. Actual sensor modality, capture time and country remain unknown.

## Answers and proposed strategy

1. **Main training source:** Elephant Detection, the 3,280-image dataset inside `roboflow_elephant_asian_african.zip`, after mixed-format annotation review and temporal/duplicate grouping. It is a candidate, not approved training data.
2. **Confirmed Asian labels:** the 348-image Elephants source inside `roboflow_elephant_main.zip` has 151 images explicitly labelled Asian Elephant. These are source labels; retain human-review status as pending.
3. **Night examples:** Elephant in night is the night-condition candidate. Low-light scenes are visible in samples. The export lacks per-image day/night/IR metadata; complete that review before condition-based evaluation.
4. **African examples:** Elephants has 197 African-labelled images. The generic source lacks a species breakdown; do not transfer species to its copies without an explicit reviewed linkage.
5. **Unsuitable sources:** none must be discarded wholesale now, but none is training-ready. Quarantine the 65 polygon rows until an explicit polygon-to-box conversion/re-annotation policy is approved; review 38 out-of-image boxes in derived copies. The species source is unsuitable as an independent evaluation-only dataset as-is. Night has too few distinct filename-derived sequences to treat 85 frames as 85 independent events.
6. **Across-source duplicates:** no byte/pixel exact matches; yes, visually matching photographs across generic/species sources. There are 289 cross-source hash candidate pairs, six reviewed and confirmed as photo reuse.
7. **Augmented variants:** export augmentation is explicitly reported absent. Related/altered copies and sequential frames are present; whether upstream transforms were generated augmentations is unknown.
8. **Existing split trustworthy:** no, especially if the datasets are combined. There is direct visual reuse across original test/train/valid, filename sequence overlap, missing capture metadata, and night lacks val/test altogether.
9. **Preserve or rebuild:** preserve original assignments as immutable provenance; rebuild the final assignments only after deduplication/group review. Do not copy Roboflow's split folders into a final merged dataset unchanged.
10. **Missing teacher metadata:** verified sites, cameras, event/session IDs, countries, per-image day/night, IR versus thermal, weather/occlusion tags, original capture dates, verified augmentation lineage, and continuous monitoring durations/ground-truth event boundaries. Generic/night species is unknown. Nepal representation is unproven.
11. **Final split design:** first link reviewed duplicates and original sequences across all sources into indivisible connected groups; review and, if approved, reduce redundant training frames. Preserve complete groups in one split, with no shared originals, derivatives or videos across splits. Use verified site/camera groups where available. If those cannot be recovered, retain whole sources together; the overlapping generic/species sources may need to remain one training pool. Hold the entire night source for a separate stress test, or use it for night training only after independent night evaluation data is available—do not divide its adjacent frames randomly. Obtain independent positive groups before claiming a representative held-out test. A 70/20/10 group-based target is provisional and only usable if independent groups and condition coverage support it. Do not force proportions by inventing groups. WCS remains a planned, undownloaded hard-negative/independent-camera candidate; review any future subset and its overlap before assigning a role. No current source is automatically an independent general-purpose test set.
12. **Before baseline evaluation:** approve source roles and a documented curation policy; resolve/quarantine invalid label rows in derived data; review empty-label negatives and species/condition metadata; resolve cross-source duplicates/sequence groups; make an auditable single-class mapping; create and validate final group-safe splits; freeze/test-manifest hashes and evaluation protocol. COCO predictions must retain only the elephant class and be remapped to the custom class consistently. Do not report event recall or false alarms/hour without labelled event sequences and monitoring durations. No baseline or training has run.

## Reproduction and review artifacts

Use the inspector and commands in [manifest documentation](../data/manifests/README.md). It requires only Pillow/PyYAML, performs no YOLO import, and refuses unsafe ZIP members or changed raw files. It reports exact identity, labels, metadata and machine-computed candidates. The visual review JSON is a separate human-readable assessment and is not overwritten by the automated inspector. No processed/elephant_v1 directory has been created.
