import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from ml.scripts.manifest import FIELDS
from ml.scripts.validate_dataset import validate
from ml.tests.test_manifest import record, write_manifest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/validate_dataset.py"
EXTRAS = ("video_id", "original_sha256", "annotation_status")


@pytest.fixture
def dataset(tmp_path):
    root = tmp_path / "dataset"
    rows = []
    for index, split in enumerate(("train", "val", "test")):
        name = f"images/{split}/sequence/frame.png"
        image = root / name
        image.parent.mkdir(parents=True)
        Image.new("RGB", (16, 16), (index * 60, 120, 80)).save(image)
        label = root / "labels" / split / "sequence/frame.txt"
        label.parent.mkdir(parents=True)
        label.write_text("0 0.5 0.5 0.25 0.25\n" if index != 1 else "")
        rows.append(
            record(
                id=split,
                file_name=name,
                source="fixture",
                split=split,
                contains_elephant="false" if index == 1 else "true",
                species="none" if index == 1 else "asian_elephant",
                site=f"site-{split}",
                camera_id=f"camera-{split}",
                event_id=f"event-{split}",
                video_id=f"video-{split}",
                original_sha256="unknown",
                annotation_status="reviewed",
            )
        )
    manifest = write_manifest(tmp_path / "manifest.csv", rows, FIELDS + EXTRAS)
    return root, manifest, rows


def save(manifest, rows):
    write_manifest(manifest, rows, FIELDS + EXTRAS)


def test_valid_nested_dataset_and_legacy_call(dataset):
    root, manifest, _ = dataset
    assert validate(root, manifest) == []
    assert validate(root) == []


@pytest.mark.parametrize(
    "label",
    [
        "1 0.5 0.5 0.2 0.2",
        "0.0 0.5 0.5 0.2 0.2",
        "0 0.5 0.5 0 0.2",
        "0 0.5 0.5 -0.2 0.2",
        "0 1.1 0.5 0.2 0.2",
        "0 -0.1 0.5 0.2 0.2",
        "0 0.1 0.5 0.4 0.2",
        "0 0.5 0.9 0.2 0.4",
        "0 nan 0.5 0.2 0.2",
        "0 0.5 inf 0.2 0.2",
        "0 0.5 0.5 0.2",
        "0 x y w h",
        "0 0.5 0.5 1.1 0.2",
    ],
)
def test_invalid_yolo_labels(dataset, label):
    root, manifest, _ = dataset
    (root / "labels/train/sequence/frame.txt").write_text(label)
    assert any("normalized and in bounds" in error for error in validate(root, manifest))


def test_full_image_box_is_valid(dataset):
    root, manifest, _ = dataset
    (root / "labels/train/sequence/frame.txt").write_text("0 0.5 0.5 1 1\n\n")
    assert validate(root, manifest) == []


@pytest.mark.parametrize("field", ["site", "camera_id", "event_id", "video_id", "original_sha256"])
def test_group_leakage(dataset, field):
    root, manifest, rows = dataset
    value = "a" * 64 if field == "original_sha256" else "shared-group"
    rows[0][field] = rows[2][field] = value
    save(manifest, rows)
    assert any(
        f"{field} {value} appears in multiple splits" in error for error in validate(root, manifest)
    )


def test_ids_are_source_qualified_and_unknown_is_not_a_group(dataset):
    root, manifest, rows = dataset
    for index, row in enumerate(rows):
        row.update(
            source=str(index),
            site="same-local-id",
            camera_id="unknown",
            event_id="unknown",
            video_id="unknown",
        )
    save(manifest, rows)
    assert validate(root, manifest) == []


def test_same_group_multiple_frames_in_one_split_is_valid(dataset):
    root, manifest, rows = dataset
    extra = dict(rows[0], id="extra", file_name="images/train/sequence/extra.png")
    Image.new("RGB", (16, 16), "blue").save(root / extra["file_name"])
    (root / "labels/train/sequence/extra.txt").write_text("0 0.5 0.5 0.2 0.2")
    save(manifest, rows + [extra])
    assert validate(root, manifest) == []


def test_exact_duplicate_across_splits(dataset):
    root, manifest, rows = dataset
    (root / rows[2]["file_name"]).write_bytes((root / rows[0]["file_name"]).read_bytes())
    assert any("Exact duplicate image" in error for error in validate(root, manifest))


def test_missing_image_and_orphan_label(dataset):
    root, manifest, rows = dataset
    (root / rows[0]["file_name"]).unlink()
    errors = validate(root, manifest)
    assert any("missing image" in e for e in errors)
    assert any("orphan label" in e for e in errors)


def test_missing_label_even_for_negative(dataset):
    root, manifest, _ = dataset
    (root / "labels/val/sequence/frame.txt").unlink()
    assert any("missing or unreadable label" in e for e in validate(root, manifest))


@pytest.mark.parametrize("split,content", [("train", ""), ("val", "0 0.5 0.5 0.2 0.2")])
def test_presence_must_match_boxes(dataset, split, content):
    root, manifest, _ = dataset
    (root / f"labels/{split}/sequence/frame.txt").write_text(content)
    assert any("contradicts label boxes" in e for e in validate(root, manifest))


def test_corrupt_image_and_label_encoding(dataset):
    root, manifest, rows = dataset
    (root / rows[0]["file_name"]).write_bytes(b"not an image")
    (root / "labels/train/sequence/frame.txt").write_bytes(b"\xff")
    errors = validate(root, manifest)
    assert any("unreadable image" in e for e in errors)
    assert any("unreadable label" in e for e in errors)


def test_duplicate_manifest_id_and_path(dataset):
    root, manifest, rows = dataset
    save(manifest, rows + [rows[0]])
    errors = validate(root, manifest)
    assert any("duplicate id" in e for e in errors)
    assert any("duplicate image path" in e for e in errors)


def test_unlisted_image(dataset):
    root, manifest, rows = dataset
    save(manifest, rows[1:])
    assert any("image missing from manifest" in e for e in validate(root, manifest))


@pytest.mark.parametrize(
    "name",
    [
        "../outside.jpg",
        "/tmp/outside.jpg",
        "images/test/sequence/frame.png",
        "images/train/../frame.png",
        "images\\train\\frame.png",
        "images/train//frame.png",
    ],
)
def test_path_traversal_and_split_mismatch(dataset, name):
    root, manifest, rows = dataset
    rows[0]["file_name"] = name
    save(manifest, rows)
    assert any("file_name must be" in e for e in validate(root, manifest))


def test_symlink_outside_root(dataset, tmp_path):
    root, manifest, rows = dataset
    outside = tmp_path / "outside.png"
    image = root / rows[0]["file_name"]
    image.rename(outside)
    image.symlink_to(outside)
    assert any("image resolves outside dataset" in e for e in validate(root, manifest))


def test_duplicate_stem(dataset):
    root, manifest, rows = dataset
    image = root / rows[0]["file_name"]
    Image.new("RGB", (16, 16), "red").save(image.with_suffix(".jpg"))
    assert any("duplicate stem" in e for e in validate(root, manifest))


@pytest.mark.parametrize(
    "changes,message",
    [
        ({"annotation_status": "pending"}, "annotation_status must be reviewed"),
        ({"contains_elephant": "unknown"}, "contains_elephant is unknown"),
        ({"species": "none"}, "positive image has species=none"),
        ({"original_sha256": "bad"}, "invalid original_sha256"),
    ],
)
def test_unreviewed_or_inconsistent_metadata(dataset, changes, message):
    root, manifest, rows = dataset
    rows[0].update(changes)
    save(manifest, rows)
    assert any(message in e for e in validate(root, manifest))


def test_empty_dataset_and_manifest(tmp_path):
    manifest = write_manifest(tmp_path / "manifest.csv", [])
    errors = validate(tmp_path / "missing", manifest)
    assert sum("no images" in e for e in errors) == 3
    assert any("no records" in e for e in errors)


def test_missing_manifest(dataset):
    root, manifest, _ = dataset
    manifest.unlink()
    assert any("Manifest:" in e for e in validate(root, manifest))


def test_cli_success_and_failure(dataset, tmp_path):
    root, manifest, _ = dataset
    command = [sys.executable, str(SCRIPT), str(root), "--manifest", str(manifest)]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    (root / "labels/train/sequence/frame.txt").unlink()
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert "missing or unreadable label" in result.stdout


def test_unknown_sites_require_whole_source_isolation(dataset):
    root, manifest, rows = dataset
    for row in rows:
        row["site"] = "unknown"
    save(manifest, rows)
    assert any("source-group fallback" in e for e in validate(root, manifest))


@pytest.mark.parametrize("unknown_index", [0, 2])
def test_fallback_includes_known_sites_regardless_of_row_order(dataset, unknown_index):
    root, manifest, rows = dataset
    rows[unknown_index]["site"] = "unknown"
    save(manifest, rows)
    assert any("source-group fallback" in e for e in validate(root, manifest))


def test_unknown_sites_with_independent_sources(dataset):
    root, manifest, rows = dataset
    for row in rows:
        row.update(site="unknown", source="source-" + row["split"])
    save(manifest, rows)
    assert validate(root, manifest) == []


@pytest.mark.parametrize("shared", [False, True])
def test_documented_source_groups(dataset, shared):
    root, manifest, rows = dataset
    for row in rows:
        row.update(site="unknown", source_group="shared" if shared else "group-" + row["split"])
    write_manifest(manifest, rows, FIELDS + EXTRAS + ("source_group",))
    errors = validate(root, manifest)
    if shared:
        assert any("source_group shared appears in multiple splits" in e for e in errors)
    else:
        assert errors == []


def test_unknown_group_triggers_fallback_even_with_other_documented_groups(dataset):
    root, manifest, rows = dataset
    for row in rows:
        row.update(site="unknown", source_group="group-" + row["split"])
    rows[1]["source_group"] = "unknown"
    write_manifest(manifest, rows, FIELDS + EXTRAS + ("source_group",))
    assert any("source-group fallback" in e for e in validate(root, manifest))


def test_missing_source_and_site_is_not_proof_of_isolation(dataset):
    root, manifest, rows = dataset
    rows[0].update(site="unknown", source="unknown")
    save(manifest, rows)
    assert any("cannot verify source-group isolation" in e for e in validate(root, manifest))


def test_same_unknown_site_source_can_have_multiple_frames_in_one_split(dataset):
    root, manifest, rows = dataset
    for row in rows:
        row.update(site="unknown", source="source-" + row["split"])
    extra = dict(rows[0], id="extra-source-frame", file_name="images/train/sequence/extra.png")
    Image.new("RGB", (16, 16), "blue").save(root / extra["file_name"])
    (root / "labels/train/sequence/extra.txt").write_text("0 0.5 0.5 0.2 0.2")
    save(manifest, rows + [extra])
    assert validate(root, manifest) == []
