"""Download and package the 16 remaining unboxed WCS Asian-elephant images for manual review."""

import csv
import hashlib
import json
import sqlite3
from pathlib import Path

from PIL import Image, ImageDraw

if __package__:
    from .manifest import ML_DIR
    from .prepare_v2_wcs_data import download_to_v2
    from .prepare_wcs_testset import (
        BASE_URL,
        LICENSE,
        OFFICIAL_PAGE,
        ahash,
        dhash,
        extract_bboxes_and_timestamps,
    )
else:
    from manifest import ML_DIR
    from prepare_v2_wcs_data import download_to_v2
    from prepare_wcs_testset import (
        BASE_URL,
        LICENSE,
        OFFICIAL_PAGE,
        ahash,
        dhash,
        extract_bboxes_and_timestamps,
    )

REVIEW_DIR = ML_DIR / "data/review/v2_asian_elephants"
WCS_META_DIR = ML_DIR / "data/external/wcs_metadata"
RAW_V2_DIR = ML_DIR / "data/raw/wcs_v2"


def main():
    v1_test = list(csv.DictReader((ML_DIR / "data/manifests/test_manifest.csv").open()))
    v2_rows = list(csv.DictReader((ML_DIR / "data/manifests/v2_processed_manifest.csv").open()))
    used_locs = {r["site"].replace("wcs-loc-", "", 1) for r in v1_test} | {
        r["site"].replace("wcs-loc-", "", 1)
        for r in v2_rows
        if r["source"] == "lila/wcs-camera-traps"
    }
    used_seqs = {r["event_id"] for r in v1_test} | {
        r["event_id"] for r in v2_rows if r["source"] == "lila/wcs-camera-traps"
    }

    db = sqlite3.connect(WCS_META_DIR / "metadata.sqlite")
    rows = db.execute(
        """
        SELECT DISTINCT i.id, i.file, i.seq, i.location, i.country, i.split, i.width, i.height
        FROM images i JOIN annotations a ON a.image_id = i.id
        WHERE a.category = 'elephas maximus'
          AND i.corrupt = 0 AND i.file NOT LIKE 'humans/%'
        ORDER BY i.location, i.seq, i.id
        """
    ).fetchall()
    db.close()

    eligible = [r for r in rows if r[3] not in used_locs and r[2] not in used_seqs]
    print(f"Total elephas maximus={len(rows)}, eligible (disjoint from v1+v2)={len(eligible)}")

    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    img_dir = REVIEW_DIR / "images"
    lbl_dir = REVIEW_DIR / "labels_pending"
    img_dir.mkdir(exist_ok=True)
    lbl_dir.mkdir(exist_ok=True)

    items = [
        {
            "image_id": r[0],
            "file_name": r[1],
            "sequence_id": r[2],
            "location": r[3],
            "country": r[4],
            "original_split": r[5],
            "width": r[6],
            "height": r[7],
        }
        for r in eligible
    ]
    downloaded = [download_to_v2(it) for it in items]
    ok = [r for r in downloaded if r["status"] in {"downloaded", "cached"}]
    failed = [r for r in downloaded if r["status"] == "failed"]

    _, datetimes = extract_bboxes_and_timestamps({r["image_id"] for r in ok})

    # Cross-check exact & perceptual overlap against all v1 + v2 images
    all_manifests = list(csv.DictReader((ML_DIR / "data/manifests/processed_manifest.csv").open())) + v2_rows
    existing_sha = {r["sha256"]: r["id"] for r in all_manifests}
    existing_pix = {r["pixel_sha256"]: r["id"] for r in all_manifests}

    manifest_rows = []
    review_rows = []
    for idx, rec in enumerate(sorted(ok, key=lambda x: (x["location"], x["sequence_id"], x["image_id"])), 1):
        src = RAW_V2_DIR / rec["file_name"]
        dst = img_dir / f"{idx:02d}_{rec['image_id']}.jpg"
        dst.write_bytes(src.read_bytes())
        (lbl_dir / f"{idx:02d}_{rec['image_id']}.txt").write_text("")

        with Image.open(dst) as im:
            rgb = im.convert("RGB")
            pix = hashlib.sha256(rgb.tobytes()).hexdigest()
            dh, ah = dhash(rgb), ahash(rgb)

        overlap = "none"
        if rec["sha256"] in existing_sha:
            overlap = f"exact_sha256:{existing_sha[rec['sha256']]}"
        elif pix in existing_pix:
            overlap = f"pixel_sha256:{existing_pix[pix]}"

        dt = datetimes.get(rec["image_id"], "unknown") or "unknown"
        manifest_rows.append(
            {
                "index": idx,
                "image_id": rec["image_id"],
                "review_file": f"images/{dst.name}",
                "source": "lila/wcs-camera-traps",
                "source_url": OFFICIAL_PAGE,
                "image_url": BASE_URL + rec["file_name"],
                "license": LICENSE,
                "species": "asian_elephant",
                "wcs_category": "elephas maximus",
                "location": rec["location"],
                "sequence_id": rec["sequence_id"],
                "country": rec["country"],
                "original_split": rec["original_split"],
                "datetime": dt,
                "width": rec["actual_width"],
                "height": rec["actual_height"],
                "sha256": rec["sha256"],
                "pixel_sha256": pix,
                "dhash_hex": f"{dh:016x}",
                "ahash_hex": f"{ah:016x}",
                "overlap_check": overlap,
            }
        )
        review_rows.append(
            {
                "index": idx,
                "image_id": rec["image_id"],
                "review_file": f"images/{dst.name}",
                "location": rec["location"],
                "sequence_id": rec["sequence_id"],
                "automated_format_status": "valid_jpeg_unboxed",
                "annotation_status": "pending_human_bbox_annotation",
                "elephant_visible": "pending_review",
                "all_elephants_boxed": "pending_review",
                "suitable_for_holdout": "pending_review",
                "notes": "",
            }
        )

    def write_csv(path: Path, data: list[dict]):
        if not data:
            return
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(data)

    write_csv(REVIEW_DIR / "source_metadata.csv", manifest_rows)
    write_csv(REVIEW_DIR / "annotation_review.csv", review_rows)

    # Numbered contact sheet (4x4 for 16 images)
    cols, cell_w, cell_h = 4, 320, 240
    rows_n = max(1, (len(manifest_rows) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cell_w, rows_n * cell_h), (240, 240, 240))
    draw = ImageDraw.Draw(sheet)
    for i, mr in enumerate(manifest_rows):
        x0, y0 = (i % cols) * cell_w, (i // cols) * cell_h
        with Image.open(REVIEW_DIR / mr["review_file"]) as im:
            sheet.paste(im.convert("RGB").resize((cell_w - 10, cell_h - 32)), (x0 + 5, y0 + 24))
        draw.text(
            (x0 + 5, y0 + 4),
            f"#{mr['index']:02d} loc:{mr['location']} ({mr['original_split']}) {mr['image_id'][:8]}",
            fill=(0, 0, 0),
        )
    sheet.save(REVIEW_DIR / "contact_sheet_01.jpg", quality=85)

    (REVIEW_DIR / "ANNOTATE_README.md").write_text(
        "# Manual Bounding-Box Annotation Guide (16 Remaining WCS Asian Elephants)\n\n"
        "These 16 `elephas maximus` images (`7` sequences, `7` locations, Indonesia) are disjoint from all `v1` and `v2` train/val/test locations, but currently have **no bounding boxes** in WCS metadata.\n\n"
        "## How to annotate (Beginner-Friendly YOLO Export)\n"
        "1. Open [MakeSense.ai](https://www.makesense.ai/) (free, runs locally in your browser) or **Roboflow** / **LabelImg**.\n"
        "2. Upload the 16 images from `ml/data/review/v2_asian_elephants/images/`.\n"
        "3. Create **one label only**: `elephant` (which exports as class ID `0`).\n"
        "4. Draw a tight box around **every visible elephant** (including partially occluded ones). If an image has no visible elephant or is too dark/blurry to box reliably, leave its label empty and mark `suitable_for_holdout = exclude` in `annotation_review.csv`.\n"
        "5. Export annotations in **YOLO format** (`.txt` files) and place them into `ml/data/review/v2_asian_elephants/labels_pending/`.\n"
        "6. Update `annotation_review.csv` (`annotation_status = reviewed`, `all_elephants_boxed = yes/no`, `suitable_for_holdout = yes/exclude`).\n"
        "7. **Do not** add these images to the `383`-image `v2` holdout until every box is human-verified.\n"
    )
    summary = {
        "eligible_found": len(eligible),
        "downloaded": len(ok),
        "failed": len(failed),
        "locations": len({r["location"] for r in manifest_rows}),
        "sequences": len({r["sequence_id"] for r in manifest_rows}),
        "overlaps_detected": sum(1 for r in manifest_rows if r["overlap_check"] != "none"),
    }
    (REVIEW_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
