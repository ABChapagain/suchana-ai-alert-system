"""Reproducible single-class YOLO11n training script (train/val only; never evaluates test)."""

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import yaml

if __package__:
    from .validate_dataset import validate
else:
    from validate_dataset import validate

DEFAULT_TRAIN_PARAMS = {
    "epochs": 100,
    "patience": 20,
    "imgsz": 640,
    "batch": 16,
    "optimizer": "auto",
    "cos_lr": True,
    "hsv_v": 0.4,
    "fliplr": 0.5,
    "flipud": 0.0,
    "mosaic": 0.8,
    "close_mosaic": 10,
    "seed": 42,
    "deterministic": True,
    "amp": True,
    "save": True,
    "save_period": 5,
    "workers": 2,
}


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_dataset_yaml(data_yaml: Path) -> tuple[dict, Path]:
    if not data_yaml.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_yaml}")
    config = yaml.safe_load(data_yaml.read_text())
    if not isinstance(config, dict):
        raise ValueError(f"Invalid dataset YAML: {data_yaml}")
    names = config.get("names")
    if isinstance(names, list):
        valid_names = names == ["elephant"]
    elif isinstance(names, dict):
        valid_names = {int(k): str(v) for k, v in names.items()} == {0: "elephant"}
    else:
        valid_names = False
    if not valid_names:
        raise ValueError(f"Dataset YAML must define single class {{0: 'elephant'}}, got {names!r}")
    root = (data_yaml.resolve().parent / config.get("path", ".")).resolve()
    if not (root / config.get("train", "images/train")).exists():
        raise FileNotFoundError(f"Training images directory missing under {root}")
    if not (root / config.get("val", "images/val")).exists():
        raise FileNotFoundError(f"Validation images directory missing under {root}")
    return config, root


def prepare_run_paths(
    data_yaml: Path,
    weights: Path,
    output: Path,
    run_name: str,
    *,
    resume: Path | None = None,
    manifest: Path | None = None,
) -> tuple[Path, Path, dict]:
    if resume is not None:
        if not resume.is_file():
            raise FileNotFoundError(f"Resume checkpoint not found: {resume}")
    elif not weights.is_file():
        raise FileNotFoundError(f"Initial weights file not found: {weights}")

    config, root = verify_dataset_yaml(data_yaml)
    errors = validate(root, manifest=manifest, splits=("train", "val"))
    if errors:
        raise ValueError("Dataset validation failed:\n" + "\n".join(errors[:20]))

    run_dir = (output / run_name).resolve()
    if run_dir.exists() and resume is None:
        raise FileExistsError(
            f"Run directory already exists: {run_dir}. Pass a new --run-name or --resume <last.pt>."
        )
    run_dir.mkdir(parents=True, exist_ok=True)

    resolved_config = {
        "path": str(root),
        "train": config.get("train", "images/train"),
        "val": config.get("val", "images/val"),
        "names": {0: "elephant"},
    }
    resolved_yaml = run_dir / "resolved_data.yaml"
    resolved_yaml.write_text(yaml.safe_dump(resolved_config, sort_keys=False))

    checksums = {}
    if weights.is_file():
        checksums["initial_weights_sha256"] = file_sha256(weights)
    if manifest is not None and manifest.is_file():
        checksums["manifest_sha256"] = file_sha256(manifest)
    for rel in ("train_manifest.csv", "val_manifest.csv"):
        candidate = data_yaml.resolve().parent / rel
        if candidate.is_file():
            checksums[rel + "_sha256"] = file_sha256(candidate)

    return run_dir, resolved_yaml, checksums


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--weights", type=Path, default=Path("yolo11n.pt"))
    parser.add_argument("--output", type=Path, default=Path("runs/elephant"))
    parser.add_argument("--run-name", default="elephant_v1_run1")
    parser.add_argument("--epochs", type=int, default=DEFAULT_TRAIN_PARAMS["epochs"])
    parser.add_argument("--patience", type=int, default=DEFAULT_TRAIN_PARAMS["patience"])
    parser.add_argument("--imgsz", type=int, default=DEFAULT_TRAIN_PARAMS["imgsz"])
    parser.add_argument("--batch", type=int, default=DEFAULT_TRAIN_PARAMS["batch"])
    parser.add_argument("--seed", type=int, default=DEFAULT_TRAIN_PARAMS["seed"])
    parser.add_argument("--workers", type=int, default=DEFAULT_TRAIN_PARAMS["workers"])
    parser.add_argument(
        "--device", default="0", help="0 for Colab GPU; cpu or mps for compatible laptops"
    )
    parser.add_argument("--resume", type=Path, default=None, help="Path to last.pt to resume")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional train/val manifest")
    args = parser.parse_args()

    import PIL
    import torch
    import ultralytics
    from ultralytics import YOLO

    run_dir, resolved_yaml, checksums = prepare_run_paths(
        args.data,
        args.weights,
        args.output,
        args.run_name,
        resume=args.resume,
        manifest=args.manifest,
    )

    train_params = {
        **DEFAULT_TRAIN_PARAMS,
        "epochs": args.epochs,
        "patience": args.patience,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "seed": args.seed,
        "workers": args.workers,
        "device": args.device,
    }
    env_info = {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "ultralytics": ultralytics.__version__,
        "pyyaml": yaml.__version__,
        "pillow": PIL.__version__,
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
    config_record = {
        "data_yaml": str(args.data),
        "weights": str(args.weights),
        "resume": str(args.resume) if args.resume else None,
        "train_params": train_params,
        "checksums": checksums,
        "environment": env_info,
    }
    (run_dir / "training_config.json").write_text(json.dumps(config_record, indent=2) + "\n")

    start = time.monotonic()
    if args.resume is not None:
        model = YOLO(str(args.resume))
        results = model.train(resume=True, device=args.device)
    else:
        model = YOLO(str(args.weights))
        results = model.train(
            data=str(resolved_yaml),
            project=str(args.output.resolve()),
            name=args.run_name,
            exist_ok=True,
            **train_params,
        )
    elapsed_sec = round(time.monotonic() - start, 2)

    best = Path(model.trainer.best)
    last = Path(model.trainer.last)
    validation = YOLO(str(best)).val(
        data=str(resolved_yaml),
        split="val",
        plots=True,
        project=str(args.output.resolve()),
        name=f"{args.run_name}_val",
        exist_ok=True,
    )
    metrics = {
        "weights": str(best),
        "best_sha256": file_sha256(best) if best.is_file() else None,
        "last_sha256": file_sha256(last) if last.is_file() else None,
        "split": "val",
        "training_duration_seconds": elapsed_sec,
        "completed_epochs": getattr(results, "epoch", None),
        "precision": float(validation.box.mp),
        "recall": float(validation.box.mr),
        "mAP50": float(validation.box.map50),
        "mAP50_95": float(validation.box.map),
    }
    (run_dir / "validation_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    print(json.dumps(metrics, indent=2))
    print("Evaluate the held-out test split only after model/settings choices are final.")


if __name__ == "__main__":
    main()
