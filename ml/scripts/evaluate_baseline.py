"""Evaluate COCO-pretrained YOLO11n baseline on frozen Suchana elephant_v1 test set."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw

if __package__:
    from .manifest import ML_DIR, read_manifest
else:
    from manifest import ML_DIR, read_manifest

REPO_ROOT = ML_DIR.parent
DEFAULT_WEIGHTS = REPO_ROOT / "detector/model/yolo11n.pt"
DEFAULT_DATASET = ML_DIR / "data/processed/elephant_v1"
DEFAULT_VAL_MANIFEST = ML_DIR / "data/manifests/val_manifest.csv"
DEFAULT_TEST_MANIFEST = ML_DIR / "data/manifests/test_manifest.csv"
DEFAULT_OUT_DIR = ML_DIR / "results/baseline"

IOU_THRESHOLDS = [round(0.50 + 0.05 * i, 2) for i in range(10)]
VAL_CONF_GRID = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50]


def resolve_elephant_class_id(names: dict[int, str] | list[str]) -> int:
    mapping = dict(enumerate(names)) if isinstance(names, list) else names
    matches = [int(k) for k, v in mapping.items() if str(v).strip().lower() == "elephant"]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one 'elephant' class in model names, found {matches}")
    return matches[0]


def filter_and_remap_predictions(
    raw_boxes: list[tuple[int, float, float, float, float, float]], elephant_class_id: int
) -> list[dict]:
    """Keep only COCO elephant predictions and remap class ID to Suchana class 0."""
    kept = []
    for cls_id, conf, x1, y1, x2, y2 in raw_boxes:
        if int(cls_id) != elephant_class_id:
            continue
        if x2 <= x1 or y2 <= y1:
            continue
        kept.append(
            {
                "class_id": 0,
                "conf": float(conf),
                "xyxy": (float(x1), float(y1), float(x2), float(y2)),
            }
        )
    kept.sort(key=lambda d: d["conf"], reverse=True)
    return kept


def yolo_to_xyxy(line: str, width: int, height: int) -> tuple[float, float, float, float]:
    _, cx, cy, w, h = map(float, line.split())
    x1 = (cx - w / 2.0) * width
    y1 = (cy - h / 2.0) * height
    x2 = (cx + w / 2.0) * width
    y2 = (cy + h / 2.0) * height
    return (x1, y1, x2, y2)


def box_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def compute_ap(recalls: list[float], precisions: list[float]) -> float:
    """COCO-style 101-point interpolated AP."""
    if not recalls:
        return 0.0
    ap = 0.0
    for r_thr in [i / 100.0 for i in range(101)]:
        p_vals = [p for r, p in zip(recalls, precisions, strict=True) if r >= r_thr]
        ap += max(p_vals) if p_vals else 0.0
    return ap / 101.0


def evaluate_predictions(
    gt_by_image: dict[str, list[tuple[float, float, float, float]]],
    preds_by_image: dict[str, list[dict]],
    image_ids: list[str],
    conf_threshold: float,
) -> dict:
    total_gt = sum(len(gt_by_image.get(i, [])) for i in image_ids)
    neg_ids = [i for i in image_ids if len(gt_by_image.get(i, [])) == 0]

    # Operating-point metrics at conf_threshold and IoU=0.50
    tp = fp = fn = fp_images = 0
    for img_id in image_ids:
        gts = gt_by_image.get(img_id, [])
        preds = [p for p in preds_by_image.get(img_id, []) if p["conf"] >= conf_threshold]
        preds.sort(key=lambda d: d["conf"], reverse=True)
        matched = set()
        img_fp = 0
        for pred in preds:
            best_iou, best_idx = 0.0, -1
            for idx, gt in enumerate(gts):
                if idx in matched:
                    continue
                iou = box_iou(pred["xyxy"], gt)
                if iou >= 0.50 and iou > best_iou:
                    best_iou, best_idx = iou, idx
            if best_idx >= 0:
                matched.add(best_idx)
                tp += 1
            else:
                fp += 1
                img_fp += 1
        fn += len(gts) - len(matched)
        if img_fp > 0:
            fp_images += 1

    neg_fp_images = sum(
        1
        for img_id in neg_ids
        if any(p["conf"] >= conf_threshold for p in preds_by_image.get(img_id, []))
    )

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    # Confidence-sweep mAP@0.50 and mAP@0.50:0.95
    all_preds = [
        (p["conf"], img_id, p["xyxy"])
        for img_id in image_ids
        for p in preds_by_image.get(img_id, [])
    ]
    all_preds.sort(key=lambda x: x[0], reverse=True)

    aps_by_iou = {}
    pr_curve = []
    for iou_thr in IOU_THRESHOLDS:
        if total_gt == 0:
            aps_by_iou[iou_thr] = None
            continue
        used = {img_id: set() for img_id in image_ids}
        cum_tp = cum_fp = 0
        recalls, precisions = [], []
        for conf, img_id, box in all_preds:
            gts = gt_by_image.get(img_id, [])
            best_iou, best_idx = 0.0, -1
            for idx, gt in enumerate(gts):
                if idx in used[img_id]:
                    continue
                iou = box_iou(box, gt)
                if iou >= iou_thr and iou > best_iou:
                    best_iou, best_idx = iou, idx
            if best_idx >= 0:
                used[img_id].add(best_idx)
                cum_tp += 1
            else:
                cum_fp += 1
            r = cum_tp / total_gt
            p = cum_tp / (cum_tp + cum_fp)
            recalls.append(r)
            precisions.append(p)
            if iou_thr == 0.50:
                pr_curve.append((conf, r, p))
        aps_by_iou[iou_thr] = compute_ap(recalls, precisions)

    valid_aps = [v for v in aps_by_iou.values() if v is not None]
    return {
        "n_images": len(image_ids),
        "n_positive_images": len(image_ids) - len(neg_ids),
        "n_negative_images": len(neg_ids),
        "n_gt_boxes": total_gt,
        "conf_threshold": conf_threshold,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "fp_images": fp_images,
        "fp_per_image": round(fp / len(image_ids), 4) if image_ids else 0.0,
        "negative_fp_images": neg_fp_images,
        "negative_fpr": round(neg_fp_images / len(neg_ids), 4) if neg_ids else None,
        "map50": round(aps_by_iou[0.50], 4) if aps_by_iou[0.50] is not None else None,
        "map50_95": round(sum(valid_aps) / len(valid_aps), 4) if valid_aps else None,
        "pr_curve_50": pr_curve,
    }


def select_threshold_on_val(
    gt_by_image: dict[str, list[tuple[float, float, float, float]]],
    preds_by_image: dict[str, list[dict]],
    val_ids: list[str],
) -> tuple[float, list[dict]]:
    sweep = []
    best_conf, best_f1 = 0.25, -1.0
    for conf in VAL_CONF_GRID:
        res = evaluate_predictions(gt_by_image, preds_by_image, val_ids, conf)
        row = {
            "conf": conf,
            "precision": res["precision"],
            "recall": res["recall"],
            "f1": res["f1"],
            "negative_fpr": res["negative_fpr"],
        }
        sweep.append(row)
        if res["f1"] > best_f1:
            best_f1 = res["f1"]
            best_conf = conf
    return best_conf, sweep


def load_ground_truth(dataset_root: Path, rows: list[dict]) -> dict[str, list[tuple[float, float, float, float]]]:
    gt = {}
    for r in rows:
        img_path = dataset_root / r["file_name"]
        lbl_path = dataset_root / r["file_name"].replace("images/", "labels/", 1)
        lbl_path = lbl_path.with_suffix(".txt")
        with Image.open(img_path) as im:
            w, h = im.size
        boxes = []
        for line in lbl_path.read_text().splitlines():
            if line.strip():
                boxes.append(yolo_to_xyxy(line, w, h))
        gt[r["id"]] = boxes
    return gt


def run_yolo_inference(model, dataset_root: Path, rows: list[dict], elephant_id: int, imgsz: int) -> dict[str, list[dict]]:
    preds = {}
    paths = [str(dataset_root / r["file_name"]) for r in rows]
    for r, res in zip(
        rows,
        model.predict(
            source=paths,
            conf=0.001,
            iou=0.70,
            imgsz=imgsz,
            max_det=300,
            classes=[elephant_id],
            stream=True,
            verbose=False,
        ),
        strict=True,
    ):
        raw = []
        if res.boxes is not None and len(res.boxes) > 0:
            cls_list = res.boxes.cls.tolist()
            conf_list = res.boxes.conf.tolist()
            xyxy_list = res.boxes.xyxy.tolist()
            for c, cf, box in zip(cls_list, conf_list, xyxy_list, strict=True):
                raw.append((int(c), float(cf), box[0], box[1], box[2], box[3]))
        preds[r["id"]] = filter_and_remap_predictions(raw, elephant_id)
    return preds


def save_plots_and_samples(
    out_dir: Path,
    dataset_root: Path,
    test_rows: list[dict],
    gt_test: dict,
    preds_test: dict,
    overall: dict,
    conf_thr: float,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Precision-Recall curve
    pr = overall.get("pr_curve_50", [])
    if pr:
        fig, ax = plt.subplots(figsize=(6, 4.5))
        ax.plot([x[1] for x in pr], [x[2] for x in pr], linewidth=2)
        ax.set_xlabel("Recall")
        ax.set_ylabel("Precision")
        ax.set_title(f"COCO YOLO11n Baseline PR Curve (IoU=0.50, mAP50={overall['map50']:.3f})")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.05)
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "precision_recall_curve.png", dpi=150)
        plt.close(fig)

    # Box-level / image-level summary confusion matrix at operating threshold
    fig, ax = plt.subplots(figsize=(5, 4))
    tp, fp, fn = overall["tp"], overall["fp"], overall["fn"]
    tn_img = overall["n_negative_images"] - overall["negative_fp_images"]
    mat = [[tp, fp], [fn, tn_img]]
    ax.imshow(mat, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Pred Elephant", "No Pred (BG)"])
    ax.set_yticklabels(["GT Elephant (boxes)", "GT Negative (images)"])
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(mat[i][j]), ha="center", va="center", color="black", fontsize=12)
    ax.set_title(f"COCO YOLO11n @ conf={conf_thr:.2f}")
    fig.tight_layout()
    fig.savefig(out_dir / "confusion_matrix.png", dpi=150)
    plt.close(fig)

    # Sample predictions (green = GT, red = pred)
    sample_dir = out_dir / "sample_predictions"
    sample_dir.mkdir(parents=True, exist_ok=True)
    picked = []
    for role in ("asian_elephant", "african_elephant", "cattle", "buffalo", "empty"):
        role_rows = [r for r in test_rows if r.get("wcs_role") == role]
        picked.extend(role_rows[:2])
    for r in picked:
        img_id = r["id"]
        with Image.open(dataset_root / r["file_name"]) as im:
            vis = im.convert("RGB")
        draw = ImageDraw.Draw(vis)
        for gt in gt_test.get(img_id, []):
            draw.rectangle(gt, outline=(0, 220, 0), width=3)
        for p in preds_test.get(img_id, []):
            if p["conf"] >= conf_thr:
                draw.rectangle(p["xyxy"], outline=(255, 40, 40), width=3)
                draw.text((p["xyxy"][0], max(0, p["xyxy"][1] - 12)), f"{p['conf']:.2f}", fill=(255, 40, 40))
        vis.save(sample_dir / f"{r.get('wcs_role', 'test')}_{img_id[:10]}.jpg", quality=85)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--val-manifest", type=Path, default=DEFAULT_VAL_MANIFEST)
    parser.add_argument("--test-manifest", type=Path, default=DEFAULT_TEST_MANIFEST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    import torch
    import ultralytics
    from ultralytics import YOLO

    args.out_dir.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(args.weights))
    elephant_id = resolve_elephant_class_id(model.names)
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"

    val_rows = read_manifest(args.val_manifest)
    test_rows = read_manifest(args.test_manifest)

    gt_val = load_ground_truth(args.dataset, val_rows)
    gt_test = load_ground_truth(args.dataset, test_rows)

    preds_val = run_yolo_inference(model, args.dataset, val_rows, elephant_id, args.imgsz)
    preds_test = run_yolo_inference(model, args.dataset, test_rows, elephant_id, args.imgsz)

    best_conf, val_sweep = select_threshold_on_val(gt_val, preds_val, [r["id"] for r in val_rows])

    test_ids = [r["id"] for r in test_rows]
    overall = evaluate_predictions(gt_test, preds_test, test_ids, best_conf)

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
        res = evaluate_predictions(gt_test, preds_test, ids, best_conf)
        res.pop("pr_curve_50", None)
        subgroups[name] = res

    # Sequence-level recall on positive WCS sequences (explicitly NOT continuous monitoring event recall)
    pos_seqs = defaultdict(list)
    for r in test_rows:
        if r["contains_elephant"] == "true":
            pos_seqs[r["event_id"]].append(r["id"])
    detected_seqs = 0
    for seq_ids in pos_seqs.values():
        if any(
            evaluate_predictions(gt_test, preds_test, [img_id], best_conf)["tp"] > 0
            for img_id in seq_ids
        ):
            detected_seqs += 1

    save_plots_and_samples(args.out_dir, args.dataset, test_rows, gt_test, preds_test, overall, best_conf)
    overall_clean = {k: v for k, v in overall.items() if k != "pr_curve_50"}

    # Write predictions.csv
    with (args.out_dir / "predictions.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["image_id", "wcs_role", "official_split", "conf", "x1", "y1", "x2", "y2"])
        for r in test_rows:
            for p in preds_test.get(r["id"], []):
                if p["conf"] >= best_conf:
                    x1, y1, x2, y2 = p["xyxy"]
                    writer.writerow([r["id"], r.get("wcs_role", "unknown"), r["original_split"], f"{p['conf']:.4f}", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}", f"{y2:.1f}"])

    config = {
        "model_name": str(args.weights),
        "weights_sha256": hashlib.sha256(args.weights.read_bytes()).hexdigest(),
        "ultralytics_version": ultralytics.__version__,
        "torch_version": torch.__version__,
        "coco_elephant_class_id": elephant_id,
        "target_class_mapping": {str(elephant_id): 0},
        "imgsz": args.imgsz,
        "selected_conf_threshold": best_conf,
        "threshold_selection_method": "F1 maximization on elephant_v1 val split only",
        "nms_iou": 0.70,
        "eval_iou": 0.50,
        "dataset_version": "elephant_v1",
        "test_manifest_sha256": hashlib.sha256(args.test_manifest.read_bytes()).hexdigest(),
        "evaluation_device": device,
    }
    metrics = {
        "overall": overall_clean,
        "subgroups": subgroups,
        "sequence_level_recall": {
            "detected_positive_sequences": detected_seqs,
            "total_positive_sequences": len(pos_seqs),
            "recall": round(detected_seqs / len(pos_seqs), 4) if pos_seqs else 0.0,
            "note": "WCS burst sequence-level recall only; NOT continuous-monitoring event recall or false alarms per hour/day.",
        },
        "val_threshold_sweep": val_sweep,
    }
    (args.out_dir / "evaluation_config.json").write_text(json.dumps(config, indent=2) + "\n")
    (args.out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    (args.out_dir / "README.md").write_text(
        f"# COCO YOLO11n Baseline Evaluation (`elephant_v1`)\n\n"
        f"- **Model:** `{args.weights}` (SHA256 `{config['weights_sha256'][:12]}...`), COCO class `{elephant_id}` (`elephant`) mapped to `0`.\n"
        f"- **Selected conf threshold (from `val`):** `{best_conf}`\n"
        f"- **Overall test (`n={overall_clean['n_images']}`):** Precision `{overall_clean['precision']}`, Recall `{overall_clean['recall']}`, mAP@0.5 `{overall_clean['map50']}`, mAP@0.5:0.95 `{overall_clean['map50_95']}`, Negative FPR `{overall_clean['negative_fpr']}`.\n"
    )
    print(json.dumps({"overall": overall_clean, "subgroups": subgroups, "sequence_level_recall": metrics["sequence_level_recall"]}, indent=2))


if __name__ == "__main__":
    main()
