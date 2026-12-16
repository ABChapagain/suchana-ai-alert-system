import csv
import hashlib
import warnings
from zipfile import ZipFile

import pytest
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from ml.scripts.inspect_roboflow import (
    annotation_audit,
    duplicate_groups,
    fingerprints,
    image_details,
    inspect_source,
    near_pairs,
    safe_extract,
    source_summary,
)
from ml.scripts.manifest import FIELDS, read_manifest
from ml.scripts.validate_dataset import validate
from ml.tests.test_manifest import record, write_manifest


def make_zip(tmp_path, names="['African Elephant', 'Asian Elephant']", label="1 0.5 0.5 0.2 0.2"):
    image = tmp_path / "sample.png"
    Image.new("RGB", (30, 30), "green").save(image)
    archive = tmp_path / "misleading-name.zip"
    with ZipFile(archive, "w") as z:
        z.writestr(
            "data.yaml",
            f"nc: 2\nnames: {names}\nroboflow:\n  project: elephants-0e4tp-vdnfo\n  workspace: fixture\n  license: CC BY 4.0\n  version: 1\n  url: https://example.test/export\n",
        )
        z.writestr("README.roboflow.txt", "YOLOv11\nNo image augmentation techniques were applied.")
        z.write(image, "train/images/sample.png")
        z.writestr("train/labels/sample.txt", label)
    return archive


def test_metadata_identity_not_zip_name_and_species_preserved(tmp_path):
    archive = make_zip(tmp_path)
    before = archive.read_bytes()
    rows, _, report = inspect_source(archive, tmp_path / "raw")
    assert report["folder"] == "asian_african"
    assert rows[0]["species"] == "asian_elephant"
    assert rows[0]["original_class"] == "Asian Elephant"
    assert rows[0]["target_class"] == "elephant"
    assert rows[0]["original_split"] == "train"
    assert rows[0]["final_split"] == rows[0]["split"] == "unknown"
    assert rows[0]["time_of_day"] == rows[0]["infrared"] == rows[0]["country"] == "unknown"
    assert archive.read_bytes() == before
    assert (
        tmp_path / "raw/asian_african/train/labels/sample.txt"
    ).read_text() == "1 0.5 0.5 0.2 0.2"


def test_ambiguous_class_is_not_normalized(tmp_path):
    rows, _, _ = inspect_source(make_zip(tmp_path, names="['0', '1']"), tmp_path / "raw")
    assert (
        rows[0]["target_class"] == rows[0]["species"] == rows[0]["contains_elephant"] == "unknown"
    )
    assert rows[0]["original_class"] == "1"


def test_invalid_geometry_does_not_erase_source_species(tmp_path):
    rows, _, report = inspect_source(
        make_zip(tmp_path, label="1 0.99 0.5 0.4 0.2"), tmp_path / "raw"
    )
    assert rows[0]["species"] == "asian_elephant"
    assert rows[0]["label_validation"] == "invalid"
    assert report["annotation_audit"]["problem_reason_counts"]["box_exceeds_image"] == 1


@pytest.mark.parametrize("name", ["../escape", "/absolute", "train/../../escape", "train\\escape"])
def test_unsafe_zip_rejected_before_writes(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("safe.txt", "safe")
        z.writestr(name, "bad")
    with pytest.raises(ValueError, match="Unsafe ZIP"):
        safe_extract(archive, tmp_path / "raw")
    assert not (tmp_path / "raw/safe.txt").exists()


def test_duplicate_zip_members_and_idempotent_raw_extraction(tmp_path):
    archive = tmp_path / "repeat.zip"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with ZipFile(archive, "w") as z:
            z.writestr("data.yaml", "same")
            z.writestr("data.yaml", "same")
    root = tmp_path / "raw"
    report = safe_extract(archive, root)
    assert report["identical_repeated_members"] == ["data.yaml"]
    before = (root / "data.yaml").stat().st_mtime_ns
    safe_extract(archive, root)
    assert (root / "data.yaml").stat().st_mtime_ns == before
    (root / "data.yaml").write_text("user change")
    with pytest.raises(ValueError, match="Refusing to overwrite"):
        safe_extract(archive, root)
    assert (root / "data.yaml").read_text() == "user change"


def test_conflicting_repeated_members_rejected(tmp_path):
    archive = tmp_path / "repeat.zip"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with ZipFile(archive, "w") as z:
            z.writestr("data.yaml", "one")
            z.writestr("data.yaml", "two")
    with pytest.raises(ValueError, match="Conflicting"):
        safe_extract(archive, tmp_path / "raw")
    assert not (tmp_path / "raw/data.yaml").exists()


def test_pixel_identity_ignores_file_metadata(tmp_path):
    from PIL.PngImagePlugin import PngInfo

    image = Image.new("RGB", (30, 30), "red")
    a, b = tmp_path / "one.png", tmp_path / "two.png"
    image.save(a)
    meta = PngInfo()
    meta.add_text("description", "different metadata")
    image.save(b, pnginfo=meta)
    assert hashlib.sha256(a.read_bytes()).digest() != hashlib.sha256(b.read_bytes()).digest()
    assert image_details(a)[0] == image_details(b)[0]


def test_exact_groups_report_cross_source_and_split():
    rows = [
        dict(id="a", sha256="same", source="one", original_split="train"),
        dict(id="b", sha256="same", source="two", original_split="test"),
    ]
    groups = duplicate_groups(rows, "sha256")
    assert len(groups) == 1
    assert groups[0]["sources"] == ["one", "two"]
    assert groups[0]["original_splits"] == ["test", "train"]


@pytest.mark.parametrize("transform", ["flip", "brightness", "resize", "crop"])
def test_near_hash_transform_candidates(tmp_path, transform):
    image = Image.new("RGB", (100, 100), "gray")
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 35, 80), fill="white")
    draw.ellipse((40, 20, 95, 65), fill="black")
    transformed = {
        "flip": ImageOps.mirror(image),
        "brightness": ImageEnhance.Brightness(image).enhance(0.7),
        "resize": image.resize((200, 200)),
        "crop": image.crop((10, 10, 90, 90)),
    }[transform]
    path = tmp_path / "one.png"
    image.save(path)
    _, variants = image_details(path)
    left = dict(id="a", pixel_sha256="one")
    right = dict(id="b", pixel_sha256="two")
    pairs = list(near_pairs([(left, variants), (right, [fingerprints(transformed)])]))
    assert len(pairs) == 1


def test_raw_validation_accepts_export_class_ids_and_keeps_missing_split_errors(tmp_path):
    archive = make_zip(tmp_path)
    rows, _, _ = inspect_source(archive, tmp_path / "raw")
    errors = validate(tmp_path / "raw/asian_african", raw=True)
    assert errors == ["val: no images", "test: no images"]
    assert rows[0]["original_class_ids"] == "1"


def test_polygon_rows_are_reported_not_converted(tmp_path):
    root = tmp_path / "train/labels"
    root.mkdir(parents=True)
    label = root / "one.txt"
    original = "0 0.1 0.1 0.5 0.1 0.5 0.5\n"
    label.write_text(original)
    report = annotation_audit(tmp_path, {0})
    assert report["row_formats"] == {"polygon_candidate": 1}
    assert label.read_text() == original


def test_inventory_summary_does_not_assign_final_splits(tmp_path):
    rows, _, _ = inspect_source(make_zip(tmp_path), tmp_path / "raw")
    summary = source_summary(rows)
    assert summary["annotations"] == 1
    assert summary["original_split_counts"] == {"train": 1}
    assert summary["train_count"] == 0
    assert summary["unassigned_count"] == 1


def test_final_split_mismatch_fails_schema(tmp_path):
    manifest = write_manifest(
        tmp_path / "manifest.csv", [record(split="train", final_split="test")]
    )
    with pytest.raises(ValueError, match="split must match"):
        read_manifest(manifest)


def test_raw_inventory_schema_round_trip(tmp_path):
    rows, _, _ = inspect_source(make_zip(tmp_path), tmp_path / "raw")
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    assert set(FIELDS) <= set(read_manifest(manifest)[0])
