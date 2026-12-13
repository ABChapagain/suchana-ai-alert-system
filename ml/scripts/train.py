"""Train only on a dataset you have permission to use; never invent evaluation results."""

import argparse
import json
from pathlib import Path

import yaml
from ultralytics import YOLO
from validate_dataset import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument(
        "--device", default="0", help="0 for Colab GPU; cpu or mps for compatible laptops"
    )
    parser.add_argument("--output", type=Path, default=Path("runs/elephant"))
    args = parser.parse_args()
    config = yaml.safe_load(args.data.read_text())
    root = (args.data.resolve().parent / config.get("path", ".")).resolve()
    errors = validate(root)
    if errors:
        raise SystemExit("\n".join(errors))
    config["path"] = str(root)
    args.output.mkdir(parents=True, exist_ok=True)
    resolved = args.output.resolve() / "resolved_data.yaml"
    resolved.write_text(yaml.safe_dump(config))
    model = YOLO("yolo11n.pt")
    model.train(
        data=str(resolved),
        epochs=args.epochs,
        imgsz=640,
        batch=args.batch,
        device=args.device,
        seed=42,
        project=str(args.output),
        name="train",
        exist_ok=False,
    )
    best = Path(model.trainer.best)
    validation = YOLO(str(best)).val(
        data=str(resolved), split="val", plots=True, project=str(args.output), name="validation"
    )
    metrics = {
        "weights": str(best),
        "split": "val",
        "precision": float(validation.box.mp),
        "recall": float(validation.box.mr),
        "mAP50": float(validation.box.map50),
        "mAP50_95": float(validation.box.map),
    }
    (args.output / "validation_metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))
    print("Evaluate the held-out test split only after model/settings choices are final.")


if __name__ == "__main__":
    main()
