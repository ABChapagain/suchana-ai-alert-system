"""Aggregate Phase 6C video evaluation results, compute statistical CIs, charts, and report."""

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = ROOT / "ml/results/video_evaluation"
EXPERIMENTS = [
    ("E1", "coco_baseline_035", "COCO YOLO11n (0.35, 3/5)"),
    ("E2", "elephant_v1_selected_050", "Elephant v1 (0.50, 3/5)"),
    ("E3", "elephant_v1_common_035", "Elephant v1 (0.35, 3/5)"),
    ("E4", "elephant_v2_confirmed_035", "Elephant v2 (0.35, 3/5)"),
    ("E5", "elephant_v2_single_frame_035", "Elephant v2 (0.35, 1/1)"),
]


def wilson_binomial_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def _binomial_upper_tail(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j)) for j in range(k, n + 1))


def _binomial_lower_tail(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j)) for j in range(0, k + 1))


def clopper_pearson_ci(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided Clopper-Pearson binomial confidence interval."""
    if n <= 0:
        return (0.0, 1.0)
    target = alpha / 2.0
    if k <= 0:
        lo = 0.0
    else:
        a, b = 0.0, k / n
        for _ in range(80):
            mid = 0.5 * (a + b)
            if _binomial_upper_tail(k, n, mid) < target:
                a = mid
            else:
                b = mid
        lo = 0.5 * (a + b)

    if k >= n:
        hi = 1.0
    else:
        a, b = k / n, 1.0
        for _ in range(80):
            mid = 0.5 * (a + b)
            if _binomial_lower_tail(k, n, mid) > target:
                a = mid
            else:
                b = mid
        hi = 0.5 * (a + b)
    return round(lo, 4), round(hi, 4)


def _poisson_cdf(k: int, mu: float) -> float:
    if mu <= 0.0:
        return 1.0
    term = math.exp(-mu)
    total = term
    for j in range(1, k + 1):
        term *= mu / j
        total += term
    return total


def poisson_exact_rate_ci(events: int, exposure_hours: float, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided Poisson rate confidence interval (equivalent to chi-square quantiles)."""
    if exposure_hours <= 0:
        return (0.0, float("inf"))
    target = alpha / 2.0
    if events <= 0:
        mu_lo = 0.0
    else:
        a, b = 0.0, float(events)
        for _ in range(80):
            mid = 0.5 * (a + b)
            # P(X >= k | mid) = 1 - P(X <= k-1 | mid)
            if (1.0 - _poisson_cdf(events - 1, mid)) < target:
                a = mid
            else:
                b = mid
        mu_lo = 0.5 * (a + b)

    a, b = float(events), max(10.0, float(events) * 5.0 + 30.0)
    while _poisson_cdf(events, b) > target:
        b *= 2.0
    for _ in range(80):
        mid = 0.5 * (a + b)
        if _poisson_cdf(events, mid) > target:
            a = mid
        else:
            b = mid
    mu_hi = 0.5 * (a + b)
    return round(mu_lo / exposure_hours, 4), round(mu_hi / exposure_hours, 4)


def build_all():
    overall_rows = []
    strict_rows = []
    subgroup_rows = []

    for exp_id, folder, label in EXPERIMENTS:
        s = json.loads((EVAL_DIR / folder / "summary_metrics.json").read_text())
        neg_hr = s["eligible_negative_seconds"] / 3600.0
        w_lo, w_hi = wilson_binomial_ci(s["matched_events"], s["gt_events"])
        cp_lo, cp_hi = clopper_pearson_ci(s["matched_events"], s["gt_events"])
        fa_lo, fa_hi = poisson_exact_rate_ci(s["false_alarm_events"], neg_hr)
        lat = s["confirmation_latency_seconds"]
        overall_rows.append(
            {
                "experiment_id": exp_id,
                "name": folder,
                "label": label,
                "gt_events": s["gt_events"],
                "confirmed_events": s["confirmed_events"],
                "matched_events": s["matched_events"],
                "missed_events": s["missed_events"],
                "false_alarm_events": s["false_alarm_events"],
                "duplicate_alerts": s["duplicate_alerts"],
                "event_recall": s["event_recall"],
                "recall_wilson_ci95_low": w_lo,
                "recall_wilson_ci95_high": w_hi,
                "recall_clopper_pearson_ci95_low": cp_lo,
                "recall_clopper_pearson_ci95_high": cp_hi,
                "event_precision": s["event_precision"],
                "event_f1": s["event_f1"],
                "eligible_negative_seconds": s["eligible_negative_seconds"],
                "false_alarms_per_hour": s["false_alarms_per_hour"],
                "fa_hr_poisson_ci95_low": fa_lo,
                "fa_hr_poisson_ci95_high": fa_hi,
                "lat_n": lat["n"],
                "lat_min_s": lat["min"],
                "lat_median_s": lat["median"],
                "lat_mean_s": lat["mean"],
                "lat_max_s": lat["max"],
            }
        )
        st = s["strict_within_event_sensitivity"]
        strict_rows.append(
            {
                "experiment_id": exp_id,
                "name": folder,
                "tol5_matched": s["matched_events"],
                "strict0_matched": st["matched_events"],
                "tol5_missed": s["missed_events"],
                "strict0_missed": st["missed_events"],
                "tol5_fa": s["false_alarm_events"],
                "strict0_fa": st["false_alarm_events"],
                "tol5_recall": s["event_recall"],
                "strict0_recall": st["event_recall"],
                "tol5_precision": s["event_precision"],
                "strict0_precision": st["event_precision"],
            }
        )

        # Subgroup breakdown from video_results.csv
        with (EVAL_DIR / folder / "video_results.csv").open(newline="", encoding="utf-8") as f:
            vrows = list(csv.DictReader(f))
        by_id = {r["video_id"]: r for r in vrows}
        subgroups = [
            ("asian_elephant", ["asian_day_002"]),
            ("african_elephant", ["african_day_001"]),
            ("unknown_elephant", ["asian_day_001"]),
            ("cattle", ["cattle_001"]),
            ("buffalo", ["buffalo_001"]),
            ("rhinoceros", ["wildlife_001"]),
            ("empty_scene", ["empty_001"]),
            ("daylight_all", list(by_id.keys())),
        ]
        for sg_name, vids in subgroups:
            sub = [by_id[v] for v in vids if v in by_id]
            subgroup_rows.append(
                {
                    "experiment_id": exp_id,
                    "subgroup": sg_name,
                    "videos": len(sub),
                    "duration_s": round(sum(float(r["duration_seconds"]) for r in sub), 3),
                    "gt_events": sum(int(r["gt_events"]) for r in sub),
                    "matched_events": sum(int(r["matched_events"]) for r in sub),
                    "false_alarms": sum(int(r["false_alarms"]) for r in sub),
                }
            )
        subgroup_rows.append(
            {
                "experiment_id": exp_id,
                "subgroup": "low_light_ir",
                "videos": 0,
                "duration_s": 0.0,
                "gt_events": 0,
                "matched_events": 0,
                "false_alarms": 0,
            }
        )

    for fname, rows in (
        ("overall_comparison.csv", overall_rows),
        ("strict_sensitivity_comparison.csv", strict_rows),
        ("subgroup_metrics.csv", subgroup_rows),
    ):
        with (EVAL_DIR / fname).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

    ablation_rows = [r for r in overall_rows if r["experiment_id"] in ("E4", "E5")]
    with (EVAL_DIR / "ablation_confirmation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ablation_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(ablation_rows)

    # Generate 6 charts
    import matplotlib.pyplot as plt

    charts_dir = EVAL_DIR / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    ids = [r["experiment_id"] for r in overall_rows]
    x = list(range(len(ids)))

    # 1. Precision, Recall, F1
    fig, ax = plt.subplots(figsize=(8, 4.5))
    w_bar = 0.25
    ax.bar([i - w_bar for i in x], [r["event_precision"] for r in overall_rows], width=w_bar, label="Precision")
    ax.bar(x, [r["event_recall"] for r in overall_rows], width=w_bar, label="Recall (n=3 GT)")
    ax.bar([i + w_bar for i in x], [r["event_f1"] for r in overall_rows], width=w_bar, label="F1")
    ax.set_xticks(x)
    ax.set_xticklabels(ids)
    ax.set_ylim(0, 1.15)
    ax.set_title("Exploratory Video Event Precision, Recall, and F1 (n=3 GT, 101.14s neg)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(charts_dir / "01_precision_recall_f1.png", dpi=150)
    plt.close(fig)

    # 2. Matched vs Missed
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(x, [r["matched_events"] for r in overall_rows], label="Matched GT (out of 3)")
    ax.bar(x, [r["missed_events"] for r in overall_rows], bottom=[r["matched_events"] for r in overall_rows], label="Missed GT")
    ax.set_xticks(x)
    ax.set_xticklabels(ids)
    ax.set_ylim(0, 4)
    ax.set_ylabel("Event count")
    ax.set_title("Matched vs Missed Ground-Truth Events")
    ax.legend()
    fig.tight_layout()
    fig.savefig(charts_dir / "02_matched_missed_events.png", dpi=150)
    plt.close(fig)

    # 3. False Alarm Counts and FA/hr
    fig, ax1 = plt.subplots(figsize=(7.5, 4))
    ax1.bar(x, [r["false_alarm_events"] for r in overall_rows], color="#c94a38", alpha=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(ids)
    ax1.set_ylabel("False alarms (count in 101.14s)")
    ax2 = ax1.twinx()
    ax2.plot(x, [r["false_alarms_per_hour"] for r in overall_rows], color="#153f36", marker="o", linewidth=2)
    ax2.set_ylabel("False alarms / hour (exploratory)")
    ax1.set_title("False Alarms and Rate per Hour (101.14s eligible negative exposure)")
    fig.tight_layout()
    fig.savefig(charts_dir / "03_false_alarms.png", dpi=150)
    plt.close(fig)

    # 4. E4 vs E5 Ablation
    fig, ax = plt.subplots(figsize=(6.5, 4))
    e4, e5 = ablation_rows[0], ablation_rows[1]
    metrics_lbl = ["Recall", "Precision", "F1", "Mean Latency (s)"]
    ax.bar([0 - 0.18, 1 - 0.18, 2 - 0.18, 3 - 0.18], [e4["event_recall"], e4["event_precision"], e4["event_f1"], e4["lat_mean_s"]], width=0.35, label="E4: 3-of-5")
    ax.bar([0 + 0.18, 1 + 0.18, 2 + 0.18, 3 + 0.18], [e5["event_recall"], e5["event_precision"], e5["event_f1"], e5["lat_mean_s"]], width=0.35, label="E5: 1-of-1")
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xticklabels(metrics_lbl)
    ax.set_title("Multi-Frame Confirmation Ablation (Elephant v2, conf=0.35)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(charts_dir / "04_confirmation_ablation.png", dpi=150)
    plt.close(fig)

    # 5. Confirmation Latency
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(x, [r["lat_mean_s"] for r in overall_rows], color="#176252")
    ax.set_xticks(x)
    ax.set_xticklabels(ids)
    ax.set_ylabel("Mean confirmation latency (s)")
    ax.set_title("Confirmation Latency from Clip Start (n=3 events each)")
    fig.tight_layout()
    fig.savefig(charts_dir / "05_confirmation_latency.png", dpi=150)
    plt.close(fig)

    # 6. Real-time & E2E Latency Breakdown
    rt = json.loads((EVAL_DIR / "realtime_performance.json").read_text())
    e2e = json.loads((EVAL_DIR / "e2e_experiment_summary.json").read_text())
    fig, ax = plt.subplots(figsize=(7, 4))
    stages = ["Median Inference", "Median Frame E2E", "Alert->Job (E2E)", "Job->MockPush (E2E)"]
    vals = [rt["inference_ms"]["median"], rt["end_to_end_frame_ms"]["median"], e2e["alert_to_job_ms"], e2e["job_to_mocked_push_ms"]]
    ax.bar(stages, vals, color="#396559")
    ax.set_ylabel("Latency (ms)")
    ax.set_title("Measured Real-Time Inference & Controlled E2E Stage Latencies")
    fig.tight_layout()
    fig.savefig(charts_dir / "06_system_latency.png", dpi=150)
    plt.close(fig)

    print("GENERATED_TABLES_AND_6_CHARTS")


if __name__ == "__main__":
    build_all()
