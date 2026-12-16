"""Shared CSV schema. Unknown metadata is explicit, never inferred."""

import csv
from pathlib import Path

ML_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ML_DIR / "data/manifests/dataset_manifest.csv"
FIELDS = (
    "id",
    "file_name",
    "source",
    "source_url",
    "license",
    "species",
    "country",
    "site",
    "camera_id",
    "event_id",
    "time_of_day",
    "condition",
    "infrared",
    "contains_elephant",
    "split",
    "original_class",
    "target_class",
    "original_split",
    "final_split",
)
ENUMS = {
    "species": {"asian_elephant", "african_elephant", "mixed", "none", "unknown"},
    "time_of_day": {"day", "night", "unknown"},
    "infrared": {"true", "false", "unknown"},
    "contains_elephant": {"true", "false", "unknown"},
    "split": {"train", "val", "test", "unknown"},
    "original_split": {"train", "val", "valid", "test", "unknown"},
    "final_split": {"train", "val", "test", "unknown"},
}


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        missing = set(FIELDS) - set(header)
        if missing or len(header) != len(set(header)):
            raise ValueError(
                f"Invalid manifest header; missing columns: {sorted(missing)}; duplicate columns are forbidden"
            )
        rows = []
        for row in reader:
            if None in row or any(value is None or not value.strip() for value in row.values()):
                raise ValueError(
                    f"Manifest line {reader.line_num}: missing/extra values; use unknown for missing metadata"
                )
            row = {key: value.strip() for key, value in row.items()}
            for field, allowed in ENUMS.items():
                if row[field] not in allowed:
                    raise ValueError(
                        f"Manifest line {reader.line_num}: invalid {field}: {row[field]}"
                    )
            for field in ("id", "file_name"):
                if row[field] == "unknown":
                    raise ValueError(f"Manifest line {reader.line_num}: {field} must be known")
            if row["final_split"] != "unknown" and row["split"] != row["final_split"]:
                raise ValueError(f"Manifest line {reader.line_num}: split must match final_split")
            rows.append(row)
        return rows
