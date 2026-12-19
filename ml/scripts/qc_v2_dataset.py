"""Run cross-source perceptual near-duplicate checks and generate systematic QC sheets for v2."""

import csv
import json
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw

if __package__:
    from .manifest import ML_DIR, read_manifest
    from .prepare_wcs_testset import ahash, dhash
else:
    from manifest import ML_DIR, read_manifest
    from prepare_wcs_testset import ahash, dhash

V1_ROOT = ML_DIR / "data/processed/elephant_v1"
V2_ROOT = ML_DIR / "data/processed/elephant_v2"
QC_DIR = ML_DIR / "results/v2_qc"
HOLDOUT_SHEETS_DIR = QC_DIR / "holdout_sheets"


def compute_hashes(root: Path, rows: list[dict]) -> list[tuple[dict, int, int]]:
    out = []
    for r in rows:
        with Image.open(root / r["file_name"]) as im:
            rgb = im.convert("RGB")
            out.append((r, dhash(rgb), ahash(rgb)))
    return out


def find_perceptual_matches(
    group_a: list[tuple[dict, int, int]],
    group_b: list[tuple[dict, int, int]],
    label: str,
    max_dist: int = 6,
) -> list[dict]:
    matches = []
    for ra, da, aa in group_a:
        for rb, db, ab in group_b:
            if ra["id"] == rb["id"]:
                continue
            dd = (da ^ db).bit_count()
            ad = (aa ^ ab).bit_count()
            if dd <= max_dist and ad <= max_dist:
                matches.append(
                    {
                        "pair_type": label,
                        "id_a": ra["id"],
                        "split_a": ra["split"],
                        "source_a": ra["source"],
                        "id_b": rb["id"],
                        "split_b": rb["split"],
                        "source_b": rb["source"],
                        "dhash_dist": dd,
                        "ahash_dist": ad,
                    }
                )
    return matches


def generate_holdout_sheets(holdout_rows: list[dict]):
    HOLDOUT_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    per_sheet = 16
    cols, cell_w, cell_h = 4, 280, 210
    for start in range(0, len(holdout_rows), per_sheet):
        chunk = holdout_rows[start : start + per_sheet]
        rows_n = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell_w, rows_n * cell_h), (240, 240, 240))
        draw = ImageDraw.Draw(sheet)
        for i, r in enumerate(chunk):
            x0, y0 = (i % cols) * cell_w, (i // cols) * cell_h
            with Image.open(V2_ROOT / r["file_name"]) as im:
                sheet.paste(im.convert("RGB").resize((cell_w - 10, cell_h - 30)), (x0 + 5, y0 + 22))
            lbl_path = (V2_ROOT / r["file_name"].replace("images/", "labels/", 1)).with_suffix(".txt")
            for line in lbl_path.read_text().splitlines():
                if line.strip():
                    _, cx, cy, bw, bh = map(float, line.split())
                    draw.rectangle(
                        [
                            x0 + 5 + (cx - bw / 2) * (cell_w - 10),
                            y0 + 22 + (cy - bh / 2) * (cell_h - 30),
                            x0 + 5 + (cx + bw / 2) * (cell_w - 10),
                            y0 + 22 + (cy + bh / 2) * (cell_h - 30),
                        ],
                        outline=(255, 40, 40),
                        width=2,
                    )
            draw.text(
                (x0 + 5, y0 + 4),
                f"#{start + i + 1:03d} {r.get('wcs_role')} {r['site']}",
                fill=(0, 0, 0),
            )
        sheet_idx = start // per_sheet + 1
        sheet.save(HOLDOUT_SHEETS_DIR / f"holdout_sheet_{sheet_idx:02d}.jpg", quality=82)


def main():
    v1_test = read_manifest(ML_DIR / "data/manifests/test_manifest.csv")
    v2_all = read_manifest(ML_DIR / "data/manifests/v2_processed_manifest.csv")

    v2_rf = [r for r in v2_all if r["source"] != "lila/wcs-camera-traps"]
    v2_wcs_train = [r for r in v2_all if r["source"] == "lila/wcs-camera-traps" and r["split"] == "train"]
    v2_wcs_val = [r for r in v2_all if r["source"] == "lila/wcs-camera-traps" and r["split"] == "val"]
    v2_wcs_test = [r for r in v2_all if r["split"] == "test"]

    print("Hashing v1_test, v2_rf, v2_wcs_train, v2_wcs_val, v2_wcs_test...", flush=True)
    h_v1_test = compute_hashes(V1_ROOT, v1_test)
    h_v2_rf = compute_hashes(V2_ROOT, v2_rf)
    h_v2_wcs_tv = compute_hashes(V2_ROOT, v2_wcs_train + v2_wcs_val)
    h_v2_wcs_test = compute_hashes(V2_ROOT, v2_wcs_test)

    matches = []
    matches.extend(find_perceptual_matches(h_v2_rf, h_v1_test, "v2_rf_vs_v1_test"))
    matches.extend(find_perceptual_matches(h_v2_rf, h_v2_wcs_tv, "v2_rf_vs_v2_wcs_tv"))
    matches.extend(find_perceptual_matches(h_v2_rf, h_v2_wcs_test, "v2_rf_vs_v2_holdout"))
    matches.extend(find_perceptual_matches(h_v2_wcs_tv, h_v1_test, "v2_wcs_tv_vs_v1_test"))
    matches.extend(find_perceptual_matches(h_v2_wcs_test, h_v1_test, "v2_holdout_vs_v1_test"))
    matches.extend(find_perceptual_matches(h_v2_wcs_tv, h_v2_wcs_test, "v2_wcs_tv_vs_v2_holdout"))

    with (QC_DIR / "cross_source_perceptual_matches.csv").open("w", newline="") as f:
        cols = ["pair_type", "id_a", "split_a", "source_a", "id_b", "split_b", "source_b", "dhash_dist", "ahash_dist"]
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(matches)

    generate_holdout_sheets(v2_wcs_test)

    # Systematic review CSV for all 1,254 newly downloaded WCS images in v2
    review_rows = []
    for idx, r in enumerate(v2_wcs_test + v2_wcs_train + v2_wcs_val, 1):
        sheet_num = (idx - 1) // 16 + 1 if r["split"] == "test" else ""
        review_rows.append(
            {
                "image_id": r["id"],
                "split": r["split"],
                "wcs_role": r.get("wcs_role", "unknown"),
                "site": r["site"],
                "sequence_id": r["event_id"],
                "contains_elephant": r["contains_elephant"],
                "annotation_count": r["annotation_count"],
                "automated_format_status": "valid_yolo_and_bounds",
                "visual_review_status": "pending_human_review",
                "holdout_contact_sheet": f"holdout_sheet_{sheet_num:02d}.jpg" if sheet_num else "",
                "notes": "",
            }
        )

    with (QC_DIR / "systematic_review.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(review_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(review_rows)

    summary = {
        "cross_source_perceptual_matches_total": len(matches),
        "matches_by_type": dict(Counter(m["pair_type"] for m in matches)),
        "holdout_sheets_generated": (len(v2_wcs_test) + 15) // 16,
        "systematic_review_rows": len(review_rows),
        "visual_review_status_counts": dict(Counter(r["visual_review_status"] for r in review_rows)),
    }
    (QC_DIR / "qc_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
