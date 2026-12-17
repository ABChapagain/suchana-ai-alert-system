"""Unit tests for reproducible training script preflight checks."""

from pathlib import Path

import pytest
from PIL import Image

from ml.scripts.train import prepare_run_paths, verify_dataset_yaml


def _make_mini_dataset(root: Path, names_yaml: str = "names:\n  0: elephant\n"):
    for split in ("train", "val"):
        (root / "images" / split).mkdir(parents=True)
        (root / "labels" / split).mkdir(parents=True)
        Image.new("RGB", (32, 32), color=(10 if split == "train" else 20, 0, 0)).save(
            root / "images" / split / f"{split}.jpg"
        )
        (root / "labels" / split / f"{split}.txt").write_text("0 0.5 0.5 0.4 0.4\n")
    yaml_path = root / "data.yaml"
    yaml_path.write_text(f"path: .\ntrain: images/train\nval: images/val\n{names_yaml}")
    return yaml_path


def test_verify_dataset_yaml_rejects_wrong_classes(tmp_path):
    yaml_path = _make_mini_dataset(tmp_path / "ds", "names:\n  0: elephant\n  1: cow\n")
    with pytest.raises(ValueError, match="single class"):
        verify_dataset_yaml(yaml_path)


def test_prepare_run_paths_validates_and_prevents_overwrite(tmp_path):
    yaml_path = _make_mini_dataset(tmp_path / "ds")
    weights = tmp_path / "yolo11n.pt"
    weights.write_bytes(b"fake-weights")
    out = tmp_path / "runs"

    run_dir, resolved, checksums = prepare_run_paths(yaml_path, weights, out, "run1")
    assert run_dir.exists()
    assert resolved.exists()
    assert "initial_weights_sha256" in checksums

    with pytest.raises(FileExistsError):
        prepare_run_paths(yaml_path, weights, out, "run1")

    with pytest.raises(FileNotFoundError):
        prepare_run_paths(yaml_path, tmp_path / "missing.pt", out, "run2")
