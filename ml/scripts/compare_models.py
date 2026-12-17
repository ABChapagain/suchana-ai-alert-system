"""Compare COCO YOLO11n baseline vs custom Suchana elephant_v1 model on frozen test set."""

import argparse
import json
from pathlib import Path

if __package__:
    from .manifest import ML_DIR
else:
    from manifest import ML_DIR


def build_comparison(baseline: dict, custom: dict) -> dict:
    b = baseline["overall"]
    c_val = custom["at_val_selected_conf"]["overall"]
    c_fix = custom["at_fixed_baseline_conf_0_35"]["overall"]
    return {
        "baseline": b,
        "custom_at_val_selected_conf": c_val,
        "custom_at_fixed_0_35": c_fix,
        "subgroups_baseline": baseline["subgroups"],
        "subgroups_custom_val_conf": custom["at_val_selected_conf"]["subgroups"],
        "subgroups_custom_fixed_0_35": custom["at_fixed_baseline_conf_0_35"]["subgroups"],
        "sequence_recall_baseline": baseline["sequence_level_recall"],
        "sequence_recall_custom_val_conf": custom["at_val_selected_conf"]["sequence_level_recall"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ML_DIR / "results/baseline/metrics.json")
    parser.add_argument("--custom", type=Path, default=ML_DIR / "results/custom_elephant_v1/metrics.json")
    parser.add_argument("--out-dir", type=Path, default=ML_DIR / "results/comparison")
    args = parser.parse_args()

    if not args.baseline.is_file():
        raise FileNotFoundError(f"Baseline metrics not found: {args.baseline}")
    if not args.custom.is_file():
        raise FileNotFoundError(
            f"Custom model metrics not found: {args.custom}. Train in Colab and run evaluate_custom.py first."
        )

    baseline = json.loads(args.baseline.read_text())
    custom = json.loads(args.custom.read_text())
    comp = build_comparison(baseline, custom)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "baseline_vs_custom.json").write_text(json.dumps(comp, indent=2) + "\n")

    b, cf, cv = comp["baseline"], comp["custom_at_fixed_0_35"], comp["custom_at_val_selected_conf"]
    md = (
        "# Baseline vs Custom YOLO11n Comparison (`elephant_v1` frozen WCS test set)\n\n"
        "| Metric | COCO Baseline (`conf=0.35`) | Custom (`conf=0.35`) | Custom (`val`-selected `conf="
        + str(cv["conf_threshold"])
        + "`) |\n|---|---:|---:|---:|\n"
        f"| Precision | {b['precision']} | {cf['precision']} | {cv['precision']} |\n"
        f"| Recall | {b['recall']} | {cf['recall']} | {cv['recall']} |\n"
        f"| F1 | {b['f1']} | {cf['f1']} | {cv['f1']} |\n"
        f"| mAP@0.5 | {b['map50']} | {cf['map50']} | {cv['map50']} |\n"
        f"| mAP@0.5:0.95 | {b['map50_95']} | {cf['map50_95']} | {cv['map50_95']} |\n"
        f"| Negative FPR | {b['negative_fpr']} | {cf['negative_fpr']} | {cv['negative_fpr']} |\n"
    )
    (args.out_dir / "COMPARISON.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
