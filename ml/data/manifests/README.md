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
