"""Compare COCO YOLO11n baseline vs custom Suchana elephant_v1 model on frozen test set."""

import argparse
import json
from pathlib import Path

if __package__:
    from .manifest import ML_DIR
else:
    from manifest import ML_DIR


def pp_delta(new_val: float | None, old_val: float | None) -> float | None:
    if new_val is None or old_val is None:
        return None
    return round((new_val - old_val) * 100.0, 2)


def build_comparison(baseline: dict, custom: dict) -> dict:
    b = baseline["overall"]
    c_val = custom["at_val_selected_conf"]["overall"]
    c_fix = custom["at_fixed_baseline_conf_0_35"]["overall"]
    sb = baseline["subgroups"]
    scv = custom["at_val_selected_conf"]["subgroups"]
    scf = custom["at_fixed_baseline_conf_0_35"]["subgroups"]

    deltas_val = {
        k: pp_delta(c_val.get(k), b.get(k))
        for k in ("precision", "recall", "f1", "map50", "map50_95", "negative_fpr")
    }
    deltas_fix = {
        k: pp_delta(c_fix.get(k), b.get(k))
        for k in ("precision", "recall", "f1", "map50", "map50_95", "negative_fpr")
    }

    return {
        "baseline": b,
        "custom_at_val_selected_conf": c_val,
        "custom_at_fixed_0_35": c_fix,
        "deltas_pp_val_selected_vs_baseline": deltas_val,
        "deltas_pp_fixed_0_35_vs_baseline": deltas_fix,
        "subgroups_baseline": sb,
        "subgroups_custom_val_conf": scv,
        "subgroups_custom_fixed_0_35": scf,
        "sequence_recall_baseline": baseline["sequence_level_recall"],
        "sequence_recall_custom_val_conf": custom["at_val_selected_conf"]["sequence_level_recall"],
        "sequence_recall_custom_fixed_0_35": custom["at_fixed_baseline_conf_0_35"][
            "sequence_level_recall"
        ],
    }


def save_charts(out_dir: Path, comp: dict):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    b, cf, cv = comp["baseline"], comp["custom_at_fixed_0_35"], comp["custom_at_val_selected_conf"]
    labels = ["Precision", "Recall", "F1", "mAP@0.5", "mAP@0.5:0.95", "Neg FPR"]
    keys = ["precision", "recall", "f1", "map50", "map50_95", "negative_fpr"]
    b_vals = [b[k] * 100 for k in keys]
    cf_vals = [cf[k] * 100 for k in keys]
    cv_vals = [cv[k] * 100 for k in keys]

    x = list(range(len(labels)))
    w = 0.26
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.bar([i - w for i in x], b_vals, width=w, label="COCO Baseline (conf=0.35)")
    ax.bar(x, cf_vals, width=w, label="Custom elephant_v1 (conf=0.35)")
    ax.bar([i + w for i in x], cv_vals, width=w, label=f"Custom elephant_v1 (conf={cv['conf_threshold']})")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Percentage (%)")
    ax.set_ylim(0, 100)
    ax.set_title("WCS External Test Set (n=611): COCO Baseline vs Custom elephant_v1")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "overall_comparison.png", dpi=150)
    plt.close(fig)

    sb, scf, scv = (
        comp["subgroups_baseline"],
        comp["subgroups_custom_fixed_0_35"],
        comp["subgroups_custom_val_conf"],
    )
    sub_labels = [
        "Asian Recall",
        "African Recall",
        "Empty FPR",
        "Cattle FPR",
        "Buffalo FPR",
        "Official Test mAP50",
    ]
    sub_pairs = [
        ("asian_elephant", "recall"),
        ("african_elephant", "recall"),
        ("empty", "negative_fpr"),
        ("cattle", "negative_fpr"),
        ("buffalo", "negative_fpr"),
        ("official_wcs_test_subset", "map50"),
    ]
    b_sub = [sb[g][m] * 100 for g, m in sub_pairs]
    cf_sub = [scf[g][m] * 100 for g, m in sub_pairs]
    cv_sub = [scv[g][m] * 100 for g, m in sub_pairs]

    x2 = list(range(len(sub_labels)))
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar([i - w for i in x2], b_sub, width=w, label="COCO Baseline (conf=0.35)")
    ax.bar(x2, cf_sub, width=w, label="Custom elephant_v1 (conf=0.35)")
    ax.bar([i + w for i in x2], cv_sub, width=w, label=f"Custom elephant_v1 (conf={cv['conf_threshold']})")
    ax.set_xticks(x2)
    ax.set_xticklabels(sub_labels, rotation=15, ha="right")
    ax.set_ylabel("Percentage (%)")
    ax.set_ylim(0, 100)
    ax.set_title("Subgroup Breakdown on Frozen WCS External Test Set")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "subgroup_comparison.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ML_DIR / "results/baseline/metrics.json")
    parser.add_argument(
        "--custom", type=Path, default=ML_DIR / "results/custom_elephant_v1/metrics.json"
    )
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
    save_charts(args.out_dir, comp)

    b, cf, cv = comp["baseline"], comp["custom_at_fixed_0_35"], comp["custom_at_val_selected_conf"]
    df, dv = comp["deltas_pp_fixed_0_35_vs_baseline"], comp["deltas_pp_val_selected_vs_baseline"]
    sb, scf, scv = (
        comp["subgroups_baseline"],
        comp["subgroups_custom_fixed_0_35"],
        comp["subgroups_custom_val_conf"],
    )

    def fmt_pp(val: float | None) -> str:
        if val is None:
            return "—"
        return f"{val:+.2f} pp"

    md = (
        "# Baseline vs Custom YOLO11n Comparison (`elephant_v1` frozen WCS test set, `n=611`)\n\n"
        "> **Note:** Training validation (`elephant_v1` `val`, `n=559`: mAP50 `0.8266`, mAP50-95 `0.4512`, Precision `0.8468`, Recall `0.7549`) is kept strictly separate from these independent external WCS test metrics.\n\n"
        "## Overall Test Metrics (`n=611`: `293` pos, `318` neg, `368` GT boxes)\n\n"
        "| Metric | COCO Baseline (`conf=0.35`) | Custom (`conf=0.35`) | Δ (`0.35`) | Custom (`val`-selected `conf="
        + str(cv["conf_threshold"])
        + "`) | Δ (`"
        + str(cv["conf_threshold"])
        + "`) |\n|---|---:|---:|---:|---:|---:|\n"
        f"| Precision | {b['precision']:.4f} | {cf['precision']:.4f} | {fmt_pp(df['precision'])} | {cv['precision']:.4f} | {fmt_pp(dv['precision'])} |\n"
        f"| Recall | {b['recall']:.4f} | {cf['recall']:.4f} | {fmt_pp(df['recall'])} | {cv['recall']:.4f} | {fmt_pp(dv['recall'])} |\n"
        f"| F1 | {b['f1']:.4f} | {cf['f1']:.4f} | {fmt_pp(df['f1'])} | {cv['f1']:.4f} | {fmt_pp(dv['f1'])} |\n"
        f"| mAP@0.5 | {b['map50']:.4f} | {cf['map50']:.4f} | {fmt_pp(df['map50'])} | {cv['map50']:.4f} | {fmt_pp(dv['map50'])} |\n"
        f"| mAP@0.5:0.95 | {b['map50_95']:.4f} | {cf['map50_95']:.4f} | {fmt_pp(df['map50_95'])} | {cv['map50_95']:.4f} | {fmt_pp(dv['map50_95'])} |\n"
        f"| Negative FPR (`n=318`) | {b['negative_fpr']:.4f} | {cf['negative_fpr']:.4f} | {fmt_pp(df['negative_fpr'])} | {cv['negative_fpr']:.4f} | {fmt_pp(dv['negative_fpr'])} |\n\n"
        "## Subgroup & Sequence Breakdown\n\n"
        "| Subgroup / Metric | COCO Baseline (`0.35`) | Custom (`0.35`) | Δ (`0.35`) | Custom (`0.50`) | Δ (`0.50`) |\n"
        "|---|---:|---:|---:|---:|---:|\n"
        f"| Asian elephant recall (`n=193`) | {sb['asian_elephant']['recall']:.4f} | {scf['asian_elephant']['recall']:.4f} | {fmt_pp(pp_delta(scf['asian_elephant']['recall'], sb['asian_elephant']['recall']))} | {scv['asian_elephant']['recall']:.4f} | {fmt_pp(pp_delta(scv['asian_elephant']['recall'], sb['asian_elephant']['recall']))} |\n"
        f"| Asian elephant mAP@0.5 | {sb['asian_elephant']['map50']:.4f} | {scf['asian_elephant']['map50']:.4f} | {fmt_pp(pp_delta(scf['asian_elephant']['map50'], sb['asian_elephant']['map50']))} | {scv['asian_elephant']['map50']:.4f} | {fmt_pp(pp_delta(scv['asian_elephant']['map50'], sb['asian_elephant']['map50']))} |\n"
        f"| African elephant recall (`n=100`) | {sb['african_elephant']['recall']:.4f} | {scf['african_elephant']['recall']:.4f} | {fmt_pp(pp_delta(scf['african_elephant']['recall'], sb['african_elephant']['recall']))} | {scv['african_elephant']['recall']:.4f} | {fmt_pp(pp_delta(scv['african_elephant']['recall'], sb['african_elephant']['recall']))} |\n"
        f"| African elephant mAP@0.5 | {sb['african_elephant']['map50']:.4f} | {scf['african_elephant']['map50']:.4f} | {fmt_pp(pp_delta(scf['african_elephant']['map50'], sb['african_elephant']['map50']))} | {scv['african_elephant']['map50']:.4f} | {fmt_pp(pp_delta(scv['african_elephant']['map50'], sb['african_elephant']['map50']))} |\n"
        f"| Empty-scene FPR (`n=198`) | {sb['empty']['negative_fpr']:.4f} | {scf['empty']['negative_fpr']:.4f} | {fmt_pp(pp_delta(scf['empty']['negative_fpr'], sb['empty']['negative_fpr']))} | {scv['empty']['negative_fpr']:.4f} | {fmt_pp(pp_delta(scv['empty']['negative_fpr'], sb['empty']['negative_fpr']))} |\n"
        f"| Cattle FPR (`n=70`) | {sb['cattle']['negative_fpr']:.4f} | {scf['cattle']['negative_fpr']:.4f} | {fmt_pp(pp_delta(scf['cattle']['negative_fpr'], sb['cattle']['negative_fpr']))} | {scv['cattle']['negative_fpr']:.4f} | {fmt_pp(pp_delta(scv['cattle']['negative_fpr'], sb['cattle']['negative_fpr']))} |\n"
        f"| Buffalo FPR (`n=50`) | {sb['buffalo']['negative_fpr']:.4f} | {scf['buffalo']['negative_fpr']:.4f} | {fmt_pp(pp_delta(scf['buffalo']['negative_fpr'], sb['buffalo']['negative_fpr']))} | {scv['buffalo']['negative_fpr']:.4f} | {fmt_pp(pp_delta(scv['buffalo']['negative_fpr'], sb['buffalo']['negative_fpr']))} |\n"
        f"| Official WCS test mAP@0.5 (`n=439`) | {sb['official_wcs_test_subset']['map50']:.4f} | {scf['official_wcs_test_subset']['map50']:.4f} | {fmt_pp(pp_delta(scf['official_wcs_test_subset']['map50'], sb['official_wcs_test_subset']['map50']))} | {scv['official_wcs_test_subset']['map50']:.4f} | {fmt_pp(pp_delta(scv['official_wcs_test_subset']['map50'], sb['official_wcs_test_subset']['map50']))} |\n"
        f"| Sequence-level recall (`n=211`) | {comp['sequence_recall_baseline']['recall']:.4f} | {comp['sequence_recall_custom_fixed_0_35']['recall']:.4f} | {fmt_pp(pp_delta(comp['sequence_recall_custom_fixed_0_35']['recall'], comp['sequence_recall_baseline']['recall']))} | {comp['sequence_recall_custom_val_conf']['recall']:.4f} | {fmt_pp(pp_delta(comp['sequence_recall_custom_val_conf']['recall'], comp['sequence_recall_baseline']['recall']))} |\n"
    )
    (args.out_dir / "COMPARISON.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
