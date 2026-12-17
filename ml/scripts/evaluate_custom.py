"""Evaluate a trained custom Suchana YOLO11n model on the frozen elephant_v1 test set."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

if __package__:
    from .evaluate_baseline import (
        DEFAULT_DATASET,
        DEFAULT_TEST_MANIFEST,
        DEFAULT_VAL_MANIFEST,
        evaluate_predictions,
        load_ground_truth,
        run_yolo_inference,
        save_plots_and_samples,
        select_threshold_on_val,
    )
    from .manifest import ML_DIR, read_manifest
else:
    from evaluate_baseline import (
        DEFAULT_DATASET,
        DEFAULT_TEST_MANIFEST,
        DEFAULT_VAL_MANIFEST,
        evaluate_predictions,
        load_ground_truth,
        run_yolo_inference,
        save_plots_and_samples,
        select_threshold_on_val,
    )
    from manifest import ML_DIR, read_manifest

DEFAULT_OUT_DIR = ML_DIR / "results/custom_elephant_v1"
FIXED_BASELINE_CONF = 0.35


def verify_custom_single_class(names: dict[int, str] | list[str]) -> int:
    """Verify custom model already uses class 0 as 'elephant'."""
    mapping = {int(k): str(v).strip().lower() for k, v in (enumerate(names) if isinstance(names, list) else names.items())}
    if mapping != {0: "elephant"}:
        raise ValueError(f"Custom Suchana model must have single class {{0: 'elephant'}}, got {mapping}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True, help="Path to trained best.pt")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--val-manifest", type=Path, default=DEFAULT_VAL_MANIFEST)
    parser.add_argument("--test-manifest", type=Path, default=DEFAULT_TEST_MANIFEST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    if not args.weights.is_file():
        raise FileNotFoundError(f"Trained weights not found: {args.weights}")

    import torch
    import ultralytics
    from ultralytics import YOLO

    args.out_dir.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(args.weights))
    elephant_id = verify_custom_single_class(model.names)
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"

    val_rows = read_manifest(args.val_manifest)
    test_rows = read_manifest(args.test_manifest)
    gt_val = load_ground_truth(args.dataset, val_rows)
    gt_test = load_ground_truth(args.dataset, test_rows)

    preds_val = run_yolo_inference(model, args.dataset, val_rows, elephant_id, args.imgsz)
    preds_test = run_yolo_inference(model, args.dataset, test_rows, elephant_id, args.imgsz)

    val_conf, val_sweep = select_threshold_on_val(gt_val, preds_val, [r["id"] for r in val_rows])
    test_ids = [r["id"] for r in test_rows]

    def evaluate_at(conf_thr: float) -> dict:
        overall = evaluate_predictions(gt_test, preds_test, test_ids, conf_thr)
        subgroups = {}
        groups_map = {
            "all_elephants": [r["id"] for r in test_rows if r["contains_elephant"] == "true"],
            "asian_elephant": [r["id"] for r in test_rows if r.get("wcs_role") == "asian_elephant"],
            "african_elephant": [r["id"] for r in test_rows if r.get("wcs_role") == "african_elephant"],
            "empty": [r["id"] for r in test_rows if r.get("wcs_role") == "empty"],
            "cattle": [r["id"] for r in test_rows if r.get("wcs_role") == "cattle"],
            "buffalo": [r["id"] for r in test_rows if r.get("wcs_role") == "buffalo"],
            "official_wcs_test_subset": [r["id"] for r in test_rows if r["original_split"] == "test"],
        }
        for name, ids in groups_map.items():
            res = evaluate_predictions(gt_test, preds_test, ids, conf_thr)
            res.pop("pr_curve_50", None)
            subgroups[name] = res

        pos_seqs = defaultdict(list)
        for r in test_rows:
            if r["contains_elephant"] == "true":
                pos_seqs[r["event_id"]].append(r["id"])
        detected_seqs = sum(
            1
            for seq_ids in pos_seqs.values()
            if any(evaluate_predictions(gt_test, preds_test, [i], conf_thr)["tp"] > 0 for i in seq_ids)
        )
        return overall, {
            "overall": {k: v for k, v in overall.items() if k != "pr_curve_50"},
            "subgroups": subgroups,
            "sequence_level_recall": {
                "detected_positive_sequences": detected_seqs,
                "total_positive_sequences": len(pos_seqs),
                "recall": round(detected_seqs / len(pos_seqs), 4) if pos_seqs else 0.0,
                "note": "WCS burst sequence-level recall only; NOT continuous-monitoring event recall.",
            },
        }

    overall_val, report_val_conf = evaluate_at(val_conf)
    _, report_fixed_conf = evaluate_at(FIXED_BASELINE_CONF)
    save_plots_and_samples(args.out_dir, args.dataset, test_rows, gt_test, preds_test, overall_val, val_conf)

    with (args.out_dir / "predictions.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["image_id", "wcs_role", "official_split", "conf", "x1", "y1", "x2", "y2"])
        for r in test_rows:
            for p in preds_test.get(r["id"], []):
                if p["conf"] >= val_conf:
                    x1, y1, x2, y2 = p["xyxy"]
                    writer.writerow([r["id"], r.get("wcs_role", "unknown"), r["original_split"], f"{p['conf']:.4f}", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}"])

    config = {
        "model_name": str(args.weights),
        "weights_sha256": hashlib.sha256(args.weights.read_bytes()).hexdigest(),
        "ultralytics_version": ultralytics.__version__,
        "torch_version": torch.__version__,
        "custom_elephant_class_id": 0,
        "imgsz": args.imgsz,
        "fixed_comparison_conf": FIXED_BASELINE_CONF,
        "val_selected_conf_threshold": val_conf,
        "threshold_selection_method": "F1 maximization on elephant_v1 val split only",
        "nms_iou": 0.70,
        "eval_iou": 0.50,
        "dataset_version": "elephant_v1",
        "test_manifest_sha256": hashlib.sha256(args.test_manifest.read_bytes()).hexdigest(),
        "evaluation_device": device,
    }
    metrics = {
        "at_val_selected_conf": report_val_conf,
        "at_fixed_baseline_conf_0_35": report_fixed_conf,
        "val_threshold_sweep": val_sweep,
    }
    (args.out_dir / "evaluation_config.json").write_text(json.dumps(config, indent=2) + "\n")
    (args.out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    print(json.dumps(metrics["at_val_selected_conf"]["overall"], indent=2))


if __name__ == "__main__":
    main()
