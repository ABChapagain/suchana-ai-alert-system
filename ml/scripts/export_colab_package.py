"""Export a portable, leak-free Colab training ZIP for Suchana elephant_v1."""

import hashlib
import json
import zipfile
from pathlib import Path

if __package__:
    from .manifest import ML_DIR
    from .train import DEFAULT_TRAIN_PARAMS
    from .validate_dataset import validate
else:
    from manifest import ML_DIR
    from train import DEFAULT_TRAIN_PARAMS
    from validate_dataset import validate

REPO_ROOT = ML_DIR.parent
PROCESSED_ROOT = ML_DIR / "data/processed/elephant_v1"
MANIFEST_DIR = ML_DIR / "data/manifests"
DEFAULT_OUT_ZIP = ML_DIR / "exports/suchana_elephant_v1_training.zip"
WEIGHTS_PATH = REPO_ROOT / "detector/model/yolo11n.pt"

PORTABLE_YAML = (
    "path: .\n"
    "train: images/train\n"
    "val: images/val\n"
    "names:\n"
    "  0: elephant\n"
)

REQUIREMENTS_COLAB = (
    "ultralytics==8.4.151\n"
    "torch==2.14.0\n"
    "PyYAML>=6,<7\n"
    "pillow>=11,<13\n"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def verify_export_zip(zip_path: Path) -> dict:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        if any("/test/" in n or n.startswith("dataset/images/test") or n.startswith("dataset/labels/test") for n in names):
            raise AssertionError("Export ZIP must NEVER contain test split files!")
        if any(".env" in n or ".git/" in n or ".sqlite" in n for n in names):
            raise AssertionError("Export ZIP contains forbidden secret/git/sqlite file!")
        yaml_text = zf.read("dataset/data.yaml").decode("utf-8")
        if "/Users/" in yaml_text or "test:" in yaml_text:
            raise AssertionError(f"Non-portable or test-referencing data.yaml:\n{yaml_text}")
        train_imgs = sum(1 for n in names if n.startswith("dataset/images/train/") and not n.endswith("/"))
        val_imgs = sum(1 for n in names if n.startswith("dataset/images/val/") and not n.endswith("/"))
        train_lbls = sum(1 for n in names if n.startswith("dataset/labels/train/") and not n.endswith("/"))
        val_lbls = sum(1 for n in names if n.startswith("dataset/labels/val/") and not n.endswith("/"))
    return {
        "train_images": train_imgs,
        "val_images": val_imgs,
        "train_labels": train_lbls,
        "val_labels": val_lbls,
        "total_entries": len(names),
    }


def main():
    errors = validate(PROCESSED_ROOT, splits=("train", "val"))
    if errors:
        raise SystemExit("Training/validation data failed validation:\n" + "\n".join(errors[:20]))

    DEFAULT_OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = DEFAULT_OUT_ZIP.with_suffix(".zip.tmp")

    provenance_text = (
        "Suchana elephant_v1 Training Package\n"
        "====================================\n\n"
        "Training & validation sources ONLY (all CC BY 4.0):\n"
        "1. Elephant Detection (roboflow-universe-projects/elephant-detection-cxnt1): 3,280 images\n"
        "2. Elephants (dikshita/elephants-0e4tp): 348 images\n"
        "3. Elephant in night (thai-elephant-dataset/elephant-in-night): 85 images\n\n"
        "External WCS Camera Traps test set is EXCLUDED from this package.\n"
        "Initial weights: Ultralytics YOLO11n COCO-pretrained (AGPL-3.0 / Ultralytics licence).\n"
    )

    weights_sha = sha256_file(WEIGHTS_PATH) if WEIGHTS_PATH.is_file() else None
    train_cfg = {
        "dataset_version": "elephant_v1",
        "train_manifest_sha256": sha256_file(MANIFEST_DIR / "train_manifest.csv"),
        "val_manifest_sha256": sha256_file(MANIFEST_DIR / "val_manifest.csv"),
        "initial_weights_sha256": weights_sha,
        "train_params": DEFAULT_TRAIN_PARAMS,
    }

    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for split in ("train", "val"):
            for folder in ("images", "labels"):
                src_dir = PROCESSED_ROOT / folder / split
                for p in sorted(src_dir.iterdir()):
                    if p.is_file():
                        zf.write(p, f"dataset/{folder}/{split}/{p.name}")

        zf.writestr("dataset/data.yaml", PORTABLE_YAML)
        zf.write(MANIFEST_DIR / "train_manifest.csv", "dataset/train_manifest.csv")
        zf.write(MANIFEST_DIR / "val_manifest.csv", "dataset/val_manifest.csv")

        for script_name in ("train.py", "validate_dataset.py", "manifest.py"):
            zf.write(ML_DIR / "scripts" / script_name, f"scripts/{script_name}")

        zf.writestr("config/training_config.json", json.dumps(train_cfg, indent=2) + "\n")
        zf.writestr("config/requirements-colab.txt", REQUIREMENTS_COLAB)

        zf.write(ML_DIR / "DATA_PLAN.md", "docs/DATA_PLAN.md")
        zf.write(ML_DIR / "results/DATASET_INSPECTION.md", "docs/DATASET_INSPECTION.md")
        zf.writestr("docs/PROVENANCE_AND_LICENCE.txt", provenance_text)

        if WEIGHTS_PATH.is_file():
            zf.write(WEIGHTS_PATH, "weights/yolo11n.pt")
            zf.writestr("weights/yolo11n.pt.sha256", f"{weights_sha}  yolo11n.pt\n")

    tmp_zip.replace(DEFAULT_OUT_ZIP)
    zip_sha = sha256_file(DEFAULT_OUT_ZIP)
    DEFAULT_OUT_ZIP.with_suffix(".zip.sha256").write_text(f"{zip_sha}  {DEFAULT_OUT_ZIP.name}\n")

    verified = verify_export_zip(DEFAULT_OUT_ZIP)
    size_bytes = DEFAULT_OUT_ZIP.stat().st_size
    summary = {
        "zip_path": str(DEFAULT_OUT_ZIP.relative_to(REPO_ROOT)),
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "sha256": zip_sha,
        "weights_included": WEIGHTS_PATH.is_file(),
        "initial_weights_sha256": weights_sha,
        **verified,
    }
    (ML_DIR / "results/colab_package_manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
