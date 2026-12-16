# Dataset manifest and raw inspection

`dataset_manifest.csv` has one row per actual image in the three independently preserved raw Roboflow exports. It now contains 3,713 records. This is an inventory, not a merged or training-ready dataset. All final split assignments are `unknown`. See [the inspection report](../../results/DATASET_INSPECTION.md) and [data plan](../../DATA_PLAN.md).

UTF-8 CSV; quote values containing commas. Core columns below are required. Use literal `unknown` for unavailable metadata, never empty cells. IDs and file paths must be known. Species comes from the exported class labels where explicit; geometry problems do not erase that provenance. Neither class labels nor empty label files have received exhaustive human review.

| Field | Meaning |
|---|---|
| id | Stable image record ID derived from source and raw relative path |
| file_name | Relative to the source root: `train/images/name.jpg`, `valid/images/name.jpg` or `test/images/name.jpg` for raw exports. Suchana layout remains `images/<split>/name.jpg` for later curated data. No traversal/absolute paths. |
| source | Export workspace/project identifier, independent of ZIP filename and stable across versions |
| source_url | Exact fork/version URL from exported data.yaml |
| license | Exact exported licence; all current exports state CC BY 4.0 |
| original_class | Semicolon-separated original class names present in this image; unknown for empty labels |
| target_class | Proposed `elephant` when source classes explicitly identify elephants; unknown for empty/ambiguous labels. No raw class IDs have been rewritten. |
| species | `asian_elephant`, `african_elephant`, `mixed`, `none`, `unknown`; none means an empty target label, subject to review |
| country | Capture country if documented; otherwise unknown (not inferred from uploader name) |
| site | Source-wide site identifier if documented; currently unknown |
| camera_id | Source-wide camera identifier if documented; currently unknown |
| event_id | Documented encounter/session identifier; currently unknown |
| time_of_day | `day`, `night`, `unknown`; currently unknown per image, even for the night-titled source |
| condition | Reviewed conditions or unknown; currently unknown |
| infrared | `true`, `false`, `unknown`; currently unknown, not inferred from monochrome appearance |
| contains_elephant | Source label indicates at least one explicit target class: true/false/unknown. False means no target rows, not independently verified absence. |
| original_split | Export assignment: train/valid/val/test/unknown. Preserved verbatim. |
| final_split | Future curated assignment: train/val/test/unknown. All current records unknown. |
| split | Compatibility field for final assignment, not original assignment. Must agree with any known final_split. All current records unknown. |

Additional provenance in the current inventory:

| Field | Meaning |
|---|---|
| source_root | Path relative to `ml/`; actual file is `ml/<source_root>/<file_name>` |
| upstream_source_url | Corresponding public project from the data plan; actual exported fork remains in source_url |
| source_version | Version from data.yaml |
| original_class_ids | Semicolon-separated original IDs present; unknown for empty labels |
| annotation_count | Number of nonblank label rows, including polygon-shaped/invalid rows; not a count of valid boxes |
| annotation_status | pending until human review; raw validation does not require reviewed status, curated validation does |
| label_validation | valid/invalid under strict detection-box validation; does not certify annotation accuracy |
| sha256 | Byte hash of the extracted image |
| pixel_sha256 | Hash of decoded RGB dimensions and pixels; detects identical content with differing file metadata |
| source_group | Provenance-backed group, currently unknown; never invent groups to bypass leakage checks |
| video_id | Verified original video identity, currently unknown |
| filename_sequence_candidate | Filename-derived video hypothesis; explicitly not verified camera/event/video metadata |
| filename_original_candidate | Filename before Roboflow `.rf.` suffix; collisions do not prove common origin |
| metadata_basis | Basis for populated semantic metadata |
| thermal | true/false/unknown; currently unknown |
| zip_file | Actual original ZIP filename; do not infer source identity from it |

Additional optional fields supported by existing workflows include frame_index, captured_at, original_sha256 (hash of a pre-conversion source asset), and permission_reference. They are not available from these exports. Original image/ZIP hashes must not be mislabelled as hashes of unseen pre-export assets.

## Reproduce inspection and summaries

Run from the repository root, with Pillow and PyYAML installed (`ml/requirements-inspection.txt`):

```sh
backend/.venv/bin/python ml/scripts/inspect_roboflow.py
backend/.venv/bin/python ml/scripts/dataset_summary.py
backend/.venv/bin/pytest ml/tests -q
```

The inspector discovers ZIPs under `ml/incoming/`, identifies the metadata project, extracts separate raw sources without overwriting changed files, and generates inventory, source summaries, exact hashes, filename-family evidence and perceptual-hash candidate pairs. Original ZIPs and raw files are preserved. Rerunning is deterministic for unchanged inputs. No detector/model inference runs.

The summary script defaults to this manifest and `ml/results/dataset_summary.json`, independent of working directory. `--manifest` and `--output` accept alternatives. Summary counts come only from manifest rows; malformed input fails without replacing previous output. Duplicate inventory rows still count as records and are rejected separately by validation.

Train/validation/test summary counts refer to **final** assignments; all are zero, with unassigned_count=3713. Original split counts and annotation totals are in `ml/results/source_inspection.json` under each source's summary. Positive/negative counts mean annotated target presence/empty labels; they are not precision/recall. Species counters count images, not individual animals or independent events. Mixed species is counted separately. Day/night/IR zero means no known values; see the unknown counters before interpreting it.

## Validate each original source

For example:

```sh
backend/.venv/bin/python ml/scripts/validate_dataset.py ml/data/raw/roboflow/asian_african --layout roboflow --files-only --report ml/results/validation/asian_african_files.json
backend/.venv/bin/python ml/scripts/validate_dataset.py ml/data/raw/roboflow/asian_african --layout roboflow --source achyuts-workspace-83r3p/elephants-0e4tp-vdnfo --report ml/results/validation/asian_african_manifest.json
```

Raw mode reads class IDs from the source data.yaml without renumbering them. It validates original train/valid/test paths. With a manifest, it filters the selected source and checks leakage against original splits. It does not confuse unknown final assignments with an approved split. The CLI prints up to 20 errors and saves the full list with `--report`; exit 1 indicates findings. The actual source failures are documented in the inspection report. Missing validation/test images in the night source are reported, not filled with invented records.

The original Suchana layout and `validate(root)` file/label compatibility call remain supported. `validate(root, manifest)` adds inventory/group checks. For a future curated single-class release, class 0 and reviewed annotation status are required. Unknown final splits cannot pass its path/split checks. Training integration is deferred.

Checks cover labels, finite normalized coordinates, positive box dimensions, image boundaries, file existence/decoding, orphan labels, duplicate paths/stems and SHA256 image duplicates. Polygon-shaped rows fail box validation and are reported; no automatic conversion/clipping occurs. The inspector additionally checks decoded pixel identity across sources and reports near-duplicate candidates (resize/brightness/flip/central-crop screens).

Known site/camera/event/video/source-group IDs must stay in one split. If a source has an unknown-site row without a documented source_group, the entire source must stay in one split, including known-site rows. Unknown site plus unknown source fails. For these raw exports, source isolation violations mean independence is not demonstrated; they are not a claim that every image is a confirmed duplicate. Filename hypotheses and near-hash matches must be reviewed before establishing groups. Cross-source copies must be linked across source namespaces. No removals or final split assignments occur during this audit.
