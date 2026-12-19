"""Export a portable, leak-free Colab training ZIP for Suchana elephant_v1 or elephant_v2."""

import argparse
import csv
import hashlib
import io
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
MANIFEST_DIR = ML_DIR / "data/manifests"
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
    "# Retain Colab CUDA torch; v1 used 2.14.1+cu130. Record actual runtime version.\n"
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
        assert zf.testzip() is None, 'ZIP CRC failure'
        names = zf.namelist()
        assert len(names) == len(set(names)), 'Duplicate ZIP entries'
        for split in ('train', 'val'):
            manifest = next(n for n in names if n.startswith('dataset/') and n.endswith(split + '_manifest.csv'))
            rows = list(csv.DictReader(io.StringIO(zf.read(manifest).decode())))
            expected = {'dataset/' + r['file_name'] for r in rows}
            actual = {n for n in names if n.startswith('dataset/images/' + split + '/')}
            assert actual == expected, 'Manifest/image mismatch'
            for r in rows:
                assert hashlib.sha256(zf.read('dataset/' + r['file_name'])).hexdigest() == r['sha256']
                label = str(Path('dataset/' + r['file_name'].replace('images/', 'labels/')).with_suffix('.txt'))
                assert label in names
        config = json.loads(zf.read('config/training_config.json'))
        for split in ('train', 'val'):
            name = next(n for n in names if n.startswith('dataset/') and n.endswith(split + '_manifest.csv'))
            assert hashlib.sha256(zf.read(name)).hexdigest() == config[split + '_manifest_sha256']
        assert hashlib.sha256(zf.read('weights/yolo11n.pt')).hexdigest() == '0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1'

        if any(
            "/test/" in n
            or n.startswith("dataset/images/test")
            or n.startswith("dataset/labels/test")
            for n in names
        ):
            raise AssertionError("Export ZIP must NEVER contain test/holdout split files!")
        if any("best.pt" in n or "last.pt" in n or ".env" in n or ".git/" in n or ".sqlite" in n for n in names):
            raise AssertionError("Export ZIP contains forbidden trained weights, secret, git, or sqlite file!")
        yaml_text = zf.read("dataset/data.yaml").decode("utf-8")
        if "/Users/" in yaml_text or "test:" in yaml_text:
            raise AssertionError(f"Non-portable or test-referencing data.yaml:\n{yaml_text}")
        train_imgs = sum(
            1 for n in names if n.startswith("dataset/images/train/") and not n.endswith("/")
        )
        val_imgs = sum(
            1 for n in names if n.startswith("dataset/images/val/") and not n.endswith("/")
        )
        train_lbls = sum(
            1 for n in names if n.startswith("dataset/labels/train/") and not n.endswith("/")
        )
        val_lbls = sum(
            1 for n in names if n.startswith("dataset/labels/val/") and not n.endswith("/")
        )
    return {
        "train_images": train_imgs,
        "val_images": val_imgs,
        "train_labels": train_lbls,
        "val_labels": val_lbls,
        "total_entries": len(names),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--version",
        choices=("elephant_v1", "elephant_v2"),
        default="elephant_v1",
        help="Dataset version to export",
    )
    parser.add_argument('--revision', choices=('original', 'r1'), default='original')
    args = parser.parse_args()

    version = args.version
    processed_root = ML_DIR / "data/processed" / version
    out_zip = ML_DIR / f"exports/suchana_{version}_training.zip"
    train_manifest_name = "train_manifest.csv" if version == "elephant_v1" else "v2_train_manifest.csv"
    val_manifest_name = "val_manifest.csv" if version == "elephant_v1" else "v2_val_manifest.csv"
    manifest_json_name = (
        "colab_package_manifest.json" if version == "elephant_v1" else "colab_package_v2_manifest.json"
    )

    if args.revision == 'r1':
        if version != 'elephant_v2':
            raise ValueError('r1 applies only to v2')
        processed_root = ML_DIR / 'data/processed/elephant_v2_r1'
        train_manifest_name = 'v2_r1_train_manifest.csv'
        val_manifest_name = 'v2_r1_val_manifest.csv'
    errors = validate(processed_root, splits=("train", "val"))
    if errors:
        raise SystemExit("Training/validation data failed validation:\n" + "\n".join(errors[:20]))

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(".zip.tmp")

    provenance_text = (
        f"Suchana {version} Training Package\n"
        "====================================\n\n"
        "Training & validation sources ONLY:\n"
        "- Roboflow sources (CC BY 4.0): Elephant Detection, Elephants (Dikshita), Elephant in night\n"
        + (
            "- WCS Camera Traps (CDLA-Permissive): wildlife hard negatives & camera-trap positives (counts in manifests)\n"
            if version == "elephant_v2"
            else ""
        )
        + "\nExternal test/holdout sets are EXCLUDED from this package.\n"
        "Initial weights: Ultralytics YOLO11n COCO-pretrained (AGPL-3.0 / Ultralytics licence).\n"
    )

    weights_sha = sha256_file(WEIGHTS_PATH) if WEIGHTS_PATH.is_file() else None
    train_cfg = {
        "dataset_version": version,
        "revision": args.revision,
        "train_manifest_sha256": sha256_file(MANIFEST_DIR / train_manifest_name),
        "val_manifest_sha256": sha256_file(MANIFEST_DIR / val_manifest_name),
        "initial_weights_sha256": weights_sha,
        "train_params": DEFAULT_TRAIN_PARAMS,
    }

    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for split in ("train", "val"):
            for folder in ("images", "labels"):
                src_dir = processed_root / folder / split
                for p in sorted(src_dir.iterdir()):
                    if p.is_file():
                        zf.write(p, f"dataset/{folder}/{split}/{p.name}")

        zf.writestr("dataset/data.yaml", PORTABLE_YAML)
        zf.write(MANIFEST_DIR / train_manifest_name, f"dataset/{train_manifest_name}")
        zf.write(MANIFEST_DIR / val_manifest_name, f"dataset/{val_manifest_name}")

        for script_name in ("train.py", "validate_dataset.py", "manifest.py"):
            zf.write(ML_DIR / "scripts" / script_name, f"scripts/{script_name}")

        zf.writestr("config/training_config.json", json.dumps(train_cfg, indent=2) + "\n")
        zf.writestr("config/requirements-colab.txt", REQUIREMENTS_COLAB)

        zf.write(ML_DIR / "DATA_PLAN.md", "docs/DATA_PLAN.md")
        zf.write(ML_DIR / "results/DATASET_INSPECTION.md", "docs/DATASET_INSPECTION.md")
        if version == "elephant_v2" and (ML_DIR / "results/V2_DATA_PLAN.md").is_file():
            zf.write(ML_DIR / "results/V2_DATA_PLAN.md", "docs/V2_DATA_PLAN.md")
        zf.writestr("docs/PROVENANCE_AND_LICENCE.txt", provenance_text)

        if WEIGHTS_PATH.is_file():
            zf.write(WEIGHTS_PATH, "weights/yolo11n.pt")
            zf.writestr("weights/yolo11n.pt.sha256", f"{weights_sha}  yolo11n.pt\n")

    verify_export_zip(tmp_zip)
    if out_zip.exists():
        previous = out_zip.with_name(out_zip.stem + '_before_r1.zip')
        if previous.exists():
            raise FileExistsError('Previous package backup already exists')
        out_zip.rename(previous)
    tmp_zip.replace(out_zip)
    zip_sha = sha256_file(out_zip)
    out_zip.with_suffix(".zip.sha256").write_text(f"{zip_sha}  {out_zip.name}\n")

    verified = verify_export_zip(out_zip)
    size_bytes = out_zip.stat().st_size
    summary = {
        "dataset_version": version,
        "revision": args.revision,
        "zip_path": str(out_zip.relative_to(REPO_ROOT)),
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "sha256": zip_sha,
        "weights_included": WEIGHTS_PATH.is_file(),
        "initial_weights_sha256": weights_sha,
        **verified,
    }
    (ML_DIR / "results" / manifest_json_name).write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
