import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ml.scripts.dataset_summary import summarize
from ml.scripts.manifest import FIELDS, read_manifest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/dataset_summary.py"


def record(**changes):
    return {
        **dict.fromkeys(FIELDS, "unknown"),
        "id": "image-1",
        "file_name": "images/train/one.jpg",
        "split": "train",
        **changes,
    }


def write_manifest(path, rows, fields=FIELDS):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_empty_manifest_summary(tmp_path):
    path = write_manifest(tmp_path / "manifest.csv", [])
    assert all(value == 0 for value in summarize(read_manifest(path)).values())


def test_actual_counts_and_unknowns(tmp_path):
    rows = [
        record(
            species="asian_elephant",
            contains_elephant="true",
            time_of_day="day",
            infrared="false",
            condition="rain",
        ),
        record(
            id="two",
            split="val",
            species="african_elephant",
            contains_elephant="true",
            time_of_day="night",
            infrared="true",
        ),
        record(id="three", split="test", species="none", contains_elephant="false"),
        record(id="four", split="test"),
        record(id="five", species="mixed", contains_elephant="true"),
    ]
    result = summarize(read_manifest(write_manifest(tmp_path / "manifest.csv", rows)))
    assert result == {
        "total_records": 5,
        "train_count": 2,
        "validation_count": 1,
        "test_count": 2,
        "unassigned_count": 0,
        "positive_images": 3,
        "negative_images": 1,
        "unknown_contains_elephant": 1,
        "asian_elephant_records": 1,
        "african_elephant_records": 1,
        "mixed_species_records": 1,
        "unknown_species_records": 1,
        "day": 1,
        "night": 1,
        "unknown_time_of_day": 3,
        "ir": 1,
        "unknown_infrared": 3,
        "unknown_conditions": 4,
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"split": "validation"},
        {"infrared": "yes"},
        {"species": "elephant"},
        {"country": ""},
        {"id": "unknown"},
    ],
)
def test_invalid_values(tmp_path, changes):
    path = write_manifest(tmp_path / "manifest.csv", [record(**changes)])
    with pytest.raises(ValueError):
        read_manifest(path)


@pytest.mark.parametrize(
    "text", ["id,file_name\n", ",".join(FIELDS + ("id",)) + "\n", ",".join(FIELDS) + "\na,b\n"]
)
def test_invalid_structure(tmp_path, text):
    path = tmp_path / "manifest.csv"
    path.write_text(text)
    with pytest.raises(ValueError):
        read_manifest(path)


def test_summary_cli_from_other_directory(tmp_path):
    manifest = write_manifest(tmp_path / "manifest.csv", [record()])
    output = tmp_path / "results/summary.json"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--manifest", str(manifest), "--output", str(output)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(output.read_text())["total_records"] == 1
    manifest.write_text("bad header\n")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--manifest", str(manifest), "--output", str(output)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert (
        json.loads(output.read_text())["total_records"] == 1
    )  # failed input never writes fake zeros
