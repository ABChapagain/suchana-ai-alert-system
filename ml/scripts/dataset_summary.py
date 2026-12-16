"""Calculate inventory counts from the manifest; these are not accuracy metrics."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

if __package__:
    from .manifest import DEFAULT_MANIFEST, ML_DIR, read_manifest
else:
    from manifest import DEFAULT_MANIFEST, ML_DIR, read_manifest


def summarize(rows: list[dict[str, str]]) -> dict:
    counts = {
        field: Counter(row[field] for row in rows)
        for field in (
            "split",
            "contains_elephant",
            "species",
            "time_of_day",
            "infrared",
            "condition",
        )
    }
    return {
        "total_records": len(rows),
        "train_count": counts["split"]["train"],
        "validation_count": counts["split"]["val"],
        "test_count": counts["split"]["test"],
        "unassigned_count": counts["split"]["unknown"],
        "positive_images": counts["contains_elephant"]["true"],
        "negative_images": counts["contains_elephant"]["false"],
        "unknown_contains_elephant": counts["contains_elephant"]["unknown"],
        "asian_elephant_records": counts["species"]["asian_elephant"],
        "african_elephant_records": counts["species"]["african_elephant"],
        "mixed_species_records": counts["species"]["mixed"],
        "unknown_species_records": counts["species"]["unknown"],
        "day": counts["time_of_day"]["day"],
        "night": counts["time_of_day"]["night"],
        "unknown_time_of_day": counts["time_of_day"]["unknown"],
        "ir": counts["infrared"]["true"],
        "unknown_infrared": counts["infrared"]["unknown"],
        "unknown_conditions": counts["condition"]["unknown"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=ML_DIR / "results/dataset_summary.json")
    args = parser.parse_args()
    try:
        result = summarize(read_manifest(args.manifest))
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"Summary failed: {exc}\n")
    if args.output.resolve() == args.manifest.resolve():
        parser.exit(1, "Output must not overwrite the manifest\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
