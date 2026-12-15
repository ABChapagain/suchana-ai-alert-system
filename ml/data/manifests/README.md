# Dataset manifest

`dataset_manifest.csv` contains one row per actual image/extracted frame. It currently has a header only: no data has been acquired. Synthetic fixtures exist only in tests. See [the data plan](../../DATA_PLAN.md) for collection and permission rules.

Use UTF-8 CSV with a header. Quote values containing commas. All listed core columns are required; additional columns are allowed. Empty cells are rejected: use the literal `unknown` for missing metadata. IDs and file paths must be known, and assigned splits must be `train`, `val` or `test`. Unknown metadata is not evidence of a negative image or permission to train.

| Field | Meaning / allowed values |
|---|---|
| id | Stable unique image/frame identifier; never reused |
| file_name | POSIX path relative to dataset root, e.g. `images/train/encounter/frame001.jpg`; no absolute paths, backslashes or `..`. Split must match the split column. |
| source | Stable source namespace; group IDs are unique within this namespace. Use unknown if unavailable. |
| source_url | Exact original asset page or unknown; a website URL is not a licence |
| license | Verified licence name/version, permission terms identifier, or unknown |
| species | `asian_elephant`, `african_elephant`, `mixed`, `none`, `unknown`; none means no elephant, not no animals |
| country | Known country of capture, otherwise unknown |
| site | Source-wide unique anonymized site ID or unknown |
| camera_id | Source-wide unique camera ID or unknown; encode the site in this ID if upstream IDs repeat across sites |
| event_id | Source-wide unique encounter/session ID or unknown; linked multi-camera encounters share an ID |
| time_of_day | `day`, `night`, `unknown` |
| condition | Reviewed condition(s), e.g. `rain;occlusion`, or unknown; multiple conditions separated by semicolons |
| infrared | `true`, `false`, `unknown`; not inferred from time of day |
| contains_elephant | `true`, `false`, `unknown`; unknown is allowed for inventory but fails release validation |
| split | `train`, `val`, `test`; val means validation |

The supplied header also includes optional provenance columns. If included, use unknown for missing values:

| Field | Meaning |
|---|---|
| source_group | Documented source-wide original collection/session group; never an invented per-image or per-split ID. Optional; unknown triggers conservative source fallback when site is unknown. |
| video_id | Source-wide unique original video/sequence ID; shared by every extracted frame |
| frame_index | Original frame index, or unknown |
| captured_at | Original timestamp with timezone where known; unknown otherwise |
| original_sha256 | SHA256 of original asset before conversions; frames from one original video share its hash |
| annotation_status | `reviewed`, `pending`, or unknown; only reviewed passes release validation when this column is present |
| permission_reference | Reference to retained permission/licence evidence or unknown; keep private documents out of public Git |

These fields do not establish legal clearance automatically. Review rights and attribution manually before training. Preserve a separate attribution ledger and sequence-duration/event ledger as described in the data plan. Never invent site/event identifiers to make leakage checks pass.

## Calculate inventory statistics

From the repository root:

```sh
backend/.venv/bin/python ml/scripts/dataset_summary.py
# Alternate input/output:
backend/.venv/bin/python ml/scripts/dataset_summary.py --manifest /path/manifest.csv --output /path/summary.json
```

Defaults resolve relative to the script, not the working directory. Output is `ml/results/dataset_summary.json`. Counts come from CSV records; they do not assert that files or labels are valid. Run dataset validation separately. Duplicate rows count as rows in the inventory and are rejected by the validator.

`asian_elephant_records` and `african_elephant_records` count exact species values; mixed rows have their own count and are not double-counted. Positive/negative/unknown presence counts partition all records. Day/night/unknown partition time of day. IR counts only explicit true. `unknown_conditions` counts exactly condition=unknown; unknown time and IR have separate counters. Zero counts in the initial summary describe an empty manifest, not measured model performance. Malformed CSV fails with a nonzero exit code and does not replace a previous summary.

## Validate files, annotations and split isolation

```sh
backend/.venv/bin/python ml/scripts/validate_dataset.py ml/dataset
# Dataset and matching manifest elsewhere:
backend/.venv/bin/python ml/scripts/validate_dataset.py /path/dataset --manifest /path/manifest.csv
# Explicit legacy file/label checks without group validation:
backend/.venv/bin/python ml/scripts/validate_dataset.py /path/dataset --files-only
backend/.venv/bin/pytest ml/tests -q
```

The default CLI checks this manifest plus the supplied dataset. It returns 0 on success and 1 on validation problems. **The current empty dataset intentionally returns 1.** All three splits must contain images. Every JPEG/PNG must have a matching `.txt` label (including an empty file for negatives), and every image must appear exactly once in the manifest. Nested directories are supported with the same relative layout under `images/<split>` and `labels/<split>`.

Checks include image decoding, label syntax, class 0, finite normalized coordinates, positive dimensions, full box bounds, missing/orphan files, duplicate stems, exact SHA256 duplicate images within/across splits, duplicate manifest IDs/paths, split/path mismatch, path traversal and external symlinks. Presence metadata must agree with annotation boxes; unknown presence and non-reviewed annotation status fail release validation.

Known site, camera, event and video IDs must remain in one split, even when the frames differ. IDs are source-qualified and source-wide: `source-a/camera-1` is distinct from `source-b/camera-1`. Rows with source=unknown share a conservative unknown namespace. Known original hashes must also remain in one split, including across different sources. Original hashes refer to source assets, potentially a whole video, and are not compared with extracted-frame hashes. Multiple frames from one group in the same split are valid; identical image files are rejected in any split.

Unknown site/camera/event/video values are never replaced with invented IDs. When a site is unknown, a known optional source_group must remain in one split. If any row from a source has both site and source_group unknown, the entire source must remain in one split, including its known-site rows. Missing both site and source fails validation. Use one stable source ID per Roboflow project across versions; keep version in provenance. A documented source_group is checked even for known-site rows. Do not create groups from the exported split names or individual filenames just to bypass checks. A successful check therefore cannot prove independence when metadata is missing. Manually review incomplete provenance, near-duplicates, annotation correctness and permissions before release. Exact hashes cannot detect recompressed/cropped versions. This tool does not download data, assign splits, infer species, or certify licensing.

The Python function `validate(root)` remains compatible with the existing training script and performs file/label checks only. Use `validate(root, manifest)` for full manifest checks. Training-script integration remains in the later training phase; run the manifest-aware CLI before training in the meantime.

## Public export intake (next phase)

All sources in [DATA_PLAN.md](../../DATA_PLAN.md) remain planned. Place the unmodified primary YOLO11 ZIP in `ml/data/raw/roboflow/primary/` (relative to repository root), preserving its filename and export README/licence. Optional species/night exports have separate `species/` and `night/` folders alongside it. Raw data is Git-ignored. Do not unzip into the curated dataset yet. Export version, class mapping, original splits and augmentation lineage will be inspected during import. The manifest remains header-only until actual assets are incorporated; its summary is still calculated from rows only. No WCS download or training is part of this step.
