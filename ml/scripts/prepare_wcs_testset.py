"""Select, download, QC, and leakage-check a bounded WCS external test subset."""

import csv
import hashlib
import json
import random
import sqlite3
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import ijson
from PIL import Image, ImageDraw, ImageOps

if __package__:
    from .manifest import ML_DIR
else:
    from manifest import ML_DIR

BASE_URL = "https://storage.googleapis.com/public-datasets-lila/wcs-unzipped/"
OFFICIAL_PAGE = "https://lila.science/datasets/wcscameratraps"
LICENSE = "CDLA-Permissive"
SEED = 42
MAX_FILES = 700

WCS_META_DIR = ML_DIR / "data/external/wcs_metadata"
RAW_WCS_DIR = ML_DIR / "data/raw/wcs"
QC_DIR = ML_DIR / "results/wcs_qc"

TARGET_ASIAN = 193
TARGET_AFRICAN = 100
TARGET_EMPTY = 200
TARGET_CATTLE = 75
TARGET_BUFFALO = 50


def dhash(image: Image.Image) -> int:
    gray = ImageOps.grayscale(image).resize((9, 8), Image.Resampling.LANCZOS)
    px = list(gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata())
    bits = 0
    for r in range(8):
        row = px[r * 9 : (r + 1) * 9]
        for c in range(8):
            bits = (bits << 1) | int(row[c] > row[c + 1])
    return bits


def ahash(image: Image.Image) -> int:
    gray = ImageOps.grayscale(image).resize((8, 8), Image.Resampling.LANCZOS)
    px = list(gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata())
    avg = sum(px) / 64
    bits = 0
    for v in px:
        bits = (bits << 1) | int(v >= avg)
    return bits


def sample_diverse(rows: list[tuple], target: int, rng: random.Random, max_per_seq: int = 2) -> list[tuple]:
    """Sample across distinct locations and sequences rather than bursting one sequence."""
    by_seq = defaultdict(list)
    for r in rows:
        by_seq[r[2]].append(r)  # r[2] is seq
    seqs = list(by_seq.keys())
    rng.shuffle(seqs)
    for s in seqs:
        rng.shuffle(by_seq[s])
    selected = []
    round_idx = 0
    while len(selected) < target and round_idx < max_per_seq:
        added = False
        for s in seqs:
            if round_idx < len(by_seq[s]):
                selected.append(by_seq[s][round_idx])
                added = True
                if len(selected) >= target:
                    break
        if not added:
            break
        round_idx += 1
    return selected


def select_candidates(db: sqlite3.Connection) -> list[dict]:
    rng = random.Random(SEED)
    accessible = "i.corrupt = 0 AND i.file NOT LIKE 'humans/%'"

    def pos_query(species: str, split_filter: str = "") -> list[tuple]:
        sql = f"""
            SELECT DISTINCT i.id, i.file, i.seq, i.location, i.country, i.split, i.width, i.height
            FROM images i
            JOIN annotations a ON a.image_id = i.id
            WHERE a.category = ? AND {accessible} {split_filter}
              AND EXISTS (
                  SELECT 1 FROM boxes b
                  WHERE b.image_id = i.id AND b.category = a.category
                    AND b.valid_box = 1 AND b.sequence_level = 0
              )
            ORDER BY i.location, i.seq, i.id
        """
        return db.execute(sql, (species,)).fetchall()

    def neg_query(category: str) -> list[tuple]:
        sql = f"""
            SELECT DISTINCT i.id, i.file, i.seq, i.location, i.country, i.split, i.width, i.height
            FROM images i
            JOIN annotations a ON a.image_id = i.id
            WHERE a.category = ? AND i.split = 'test' AND {accessible}
              AND NOT EXISTS (
                  SELECT 1 FROM annotations a2
                  WHERE a2.image_id = i.id
                    AND a2.category IN ('elephas maximus', 'loxodonta africana', 'human')
              )
              AND NOT EXISTS (
                  SELECT 1 FROM boxes b
                  WHERE b.image_id = i.id
                    AND b.category IN ('elephas maximus', 'loxodonta africana', 'human')
              )
            ORDER BY i.location, i.seq, i.id
        """
        return db.execute(sql, (category,)).fetchall()

    asian_rows = pos_query("elephas maximus")[:TARGET_ASIAN]
    african_rows = sample_diverse(
        pos_query("loxodonta africana", "AND i.split = 'test'"), TARGET_AFRICAN, rng, max_per_seq=2
    )
    empty_rows = sample_diverse(neg_query("empty"), TARGET_EMPTY, rng, max_per_seq=1)
    cattle_rows = sample_diverse(neg_query("bos taurus"), TARGET_CATTLE, rng, max_per_seq=1)
    buffalo_rows = sample_diverse(neg_query("syncerus caffer"), TARGET_BUFFALO, rng, max_per_seq=2)

    selected = []
    seen_ids = set()
    for role, species_label, contains_elephant, rows in (
        ("asian_elephant", "asian_elephant", "true", asian_rows),
        ("african_elephant", "african_elephant", "true", african_rows),
        ("empty", "none", "false", empty_rows),
        ("cattle", "none", "false", cattle_rows),
        ("buffalo", "none", "false", buffalo_rows),
    ):
        for img_id, file_name, seq, loc, country, split, w, h in rows:
            if img_id in seen_ids:
                continue
            seen_ids.add(img_id)
            selected.append(
                {
                    "image_id": img_id,
                    "file_name": file_name,
                    "sequence_id": seq,
                    "location": loc,
                    "country": country,
                    "original_split": split,
                    "width": w,
                    "height": h,
                    "role": role,
                    "species": species_label,
                    "contains_elephant": contains_elephant,
                    "wcs_category": (
                        "elephas maximus"
                        if role == "asian_elephant"
                        else "loxodonta africana"
                        if role == "african_elephant"
                        else "bos taurus"
                        if role == "cattle"
                        else "syncerus caffer"
                        if role == "buffalo"
                        else "empty"
                    ),
                }
            )
    if len(selected) > MAX_FILES:
        raise RuntimeError(f"Selected {len(selected)} files exceeds MAX_FILES={MAX_FILES}")
    return selected


def download_one(item: dict) -> dict:
    dest = RAW_WCS_DIR / item["file_name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = BASE_URL + item["file_name"]
    if dest.exists() and dest.stat().st_size > 0:
        try:
            with Image.open(dest) as im:
                im.verify()
            with Image.open(dest) as im:
                w, h = im.size
            return {
                **item,
                "status": "cached",
                "bytes": dest.stat().st_size,
                "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
                "actual_width": w,
                "actual_height": h,
            }
        except Exception:
            dest.unlink(missing_ok=True)

    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Suchana-ML-Research/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            tmp = dest.with_suffix(".tmp")
            tmp.write_bytes(data)
            with Image.open(tmp) as im:
                im.verify()
            with Image.open(tmp) as im:
                w, h = im.size
            tmp.replace(dest)
            return {
                **item,
                "status": "downloaded",
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "actual_width": w,
                "actual_height": h,
            }
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last_err = str(exc)
            time.sleep(1.0 * (attempt + 1))
    return {**item, "status": "failed", "error": last_err}


def extract_bboxes_and_timestamps(selected_ids: set[str]) -> tuple[dict[str, list], dict[str, str]]:
    boxes_by_id = defaultdict(list)
    box_json = WCS_META_DIR / "wcs_20220205_bboxes_with_classes.json"
    with box_json.open("rb") as f:
        cats = {int(c["id"]): c["name"] for c in ijson.items(f, "categories.item")}
    with box_json.open("rb") as f:
        for ann in ijson.items(f, "annotations.item", use_float=True):
            img_id = ann.get("image_id")
            if img_id not in selected_ids:
                continue
            cat_name = cats.get(int(ann["category_id"]), "unknown")
            boxes_by_id[img_id].append(
                {
                    "category": cat_name,
                    "bbox": ann.get("bbox"),
                    "sequence_level": bool(ann.get("sequence_level_annotation", False)),
                }
            )

    datetimes = {}
    img_json = WCS_META_DIR / "wcs_camera_traps.json"
    with img_json.open("rb") as f:
        for img in ijson.items(f, "images.item", use_float=True):
            if img["id"] in selected_ids:
                datetimes[img["id"]] = img.get("datetime") or "unknown"
    return boxes_by_id, datetimes


def convert_to_yolo(
    record: dict, box_entries: list[dict]
) -> tuple[bool, list[str], str]:
    if record["contains_elephant"] == "false":
        for b in box_entries:
            if b["category"] in {"elephas maximus", "loxodonta africana"}:
                return False, [], "negative_has_elephant_box"
        return True, [], "verified_negative"

    w, h = record["actual_width"], record["actual_height"]
    expected_cat = record["wcs_category"]
    lines = []
    for b in box_entries:
        if b["sequence_level"]:
            continue
        if b["category"] != expected_cat:
            continue
        bbox = b["bbox"]
        if not isinstance(bbox, list) or len(bbox) != 4:
            continue
        x, y, bw, bh = map(float, bbox)
        if bw <= 0 or bh <= 0:
            continue
        # Clamp tiny rounding within 1px; reject larger out-of-bounds
        if x < -1.0 or y < -1.0 or x + bw > w + 1.0 or y + bh > h + 1.0:
            return False, [], f"bbox_out_of_bounds:{bbox}"
        x1 = max(0.0, x)
        y1 = max(0.0, y)
        x2 = min(float(w), x + bw)
        y2 = min(float(h), y + bh)
        nw = (x2 - x1) / w
        nh = (y2 - y1) / h
        nx = (x1 + x2) / (2.0 * w)
        ny = (y1 + y2) / (2.0 * h)
        if not (0 < nw <= 1 and 0 < nh <= 1 and 0 <= nx <= 1 and 0 <= ny <= 1):
            return False, [], f"invalid_normalized_box:{nx},{ny},{nw},{nh}"
        lines.append(f"0 {nx:.6f} {ny:.6f} {nw:.6f} {nh:.6f}")

    if not lines:
        return False, [], "no_valid_image_level_elephant_box"
    return True, lines, "verified_elephant_boxes"


def check_roboflow_leakage(wcs_records: list[dict]) -> dict:
    rf_manifest = list(csv.DictReader((ML_DIR / "data/manifests/processed_manifest.csv").open()))
    rf_sha = {r["sha256"]: r["id"] for r in rf_manifest}
    rf_pix = {r["pixel_sha256"]: r["id"] for r in rf_manifest}
    rf_hashes = []
    processed_root = ML_DIR / "data/processed/elephant_v1"
    for r in rf_manifest:
        with Image.open(processed_root / r["file_name"]) as im:
            rf_hashes.append((r["id"], dhash(im), ahash(im)))

    excluded = []
    suspicious = []
    for rec in wcs_records:
        path = RAW_WCS_DIR / rec["file_name"]
        if rec["sha256"] in rf_sha:
            excluded.append((rec["image_id"], "exact_sha256", rf_sha[rec["sha256"]]))
            continue
        with Image.open(path) as im:
            rgb = im.convert("RGB")
            pix = hashlib.sha256(rgb.tobytes()).hexdigest()
            rec["pixel_sha256"] = pix
            if pix in rf_pix:
                excluded.append((rec["image_id"], "exact_pixel_sha256", rf_pix[pix]))
                continue
            dh, ah = dhash(rgb), ahash(rgb)
            best = None
            for rf_id, r_dh, r_ah in rf_hashes:
                dd = (dh ^ r_dh).bit_count()
                ad = (ah ^ r_ah).bit_count()
                if dd <= 6 and ad <= 6:
                    best = (rf_id, dd, ad)
                    break
            if best is not None:
                suspicious.append(
                    {
                        "wcs_id": rec["image_id"],
                        "rf_id": best[0],
                        "dhash_dist": best[1],
                        "ahash_dist": best[2],
                    }
                )
    return {
        "excluded_exact": excluded,
        "suspicious_perceptual": suspicious,
    }


def make_contact_sheet(records: list[dict], labels_map: dict[str, list[str]], out_path: Path, title: str):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sample = records[:16]
    if not sample:
        return
    cols, cell_w, cell_h = 4, 280, 210
    rows = (len(sample) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (240, 240, 240))
    draw = ImageDraw.Draw(sheet)
    for idx, rec in enumerate(sample):
        x0 = (idx % cols) * cell_w
        y0 = (idx // cols) * cell_h
        with Image.open(RAW_WCS_DIR / rec["file_name"]) as im:
            rgb = im.convert("RGB").resize((cell_w - 10, cell_h - 30))
            sheet.paste(rgb, (x0 + 5, y0 + 22))
        for line in labels_map.get(rec["image_id"], []):
            _, cx, cy, bw, bh = map(float, line.split())
            rx1 = x0 + 5 + (cx - bw / 2) * (cell_w - 10)
            ry1 = y0 + 22 + (cy - bh / 2) * (cell_h - 30)
            rx2 = x0 + 5 + (cx + bw / 2) * (cell_w - 10)
            ry2 = y0 + 22 + (cy + bh / 2) * (cell_h - 30)
            draw.rectangle([rx1, ry1, rx2, ry2], outline=(255, 40, 40), width=2)
        draw.text(
            (x0 + 5, y0 + 4),
            f"{rec['role']} ({rec['original_split']}) loc:{rec['location']}",
            fill=(0, 0, 0),
        )
    sheet.save(out_path, quality=85)


def main():
    db = sqlite3.connect(WCS_META_DIR / "metadata.sqlite")
    selected = select_candidates(db)
    db.close()
    print(f"Selected {len(selected)} WCS candidates: {Counter(r['role'] for r in selected)}", flush=True)

    results = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(download_one, item) for item in selected]
        for fut in as_completed(futures):
            results.append(fut.result())

    ok = [r for r in results if r["status"] in {"downloaded", "cached"}]
    failed = [r for r in results if r["status"] == "failed"]
    print(f"Downloaded/cached: {len(ok)}, failed: {len(failed)}", flush=True)

    ok_ids = {r["image_id"] for r in ok}
    boxes_by_id, datetimes = extract_bboxes_and_timestamps(ok_ids)

    labels_map = {}
    qc_excluded = []
    verified = []
    for rec in sorted(ok, key=lambda r: (r["role"], r["image_id"])):
        rec["datetime"] = datetimes.get(rec["image_id"], "unknown")
        valid, lines, reason = convert_to_yolo(rec, boxes_by_id.get(rec["image_id"], []))
        if not valid:
            qc_excluded.append({"image_id": rec["image_id"], "role": rec["role"], "reason": reason})
            continue
        labels_map[rec["image_id"]] = lines
        rec["yolo_labels"] = lines
        verified.append(rec)

    leakage = check_roboflow_leakage(verified)
    excluded_ids = {x[0] for x in leakage["excluded_exact"]} | {
        x["wcs_id"] for x in leakage["suspicious_perceptual"]
    }
    final_records = [r for r in verified if r["image_id"] not in excluded_ids]

    make_contact_sheet(
        [r for r in final_records if r["role"] == "asian_elephant"],
        labels_map,
        QC_DIR / "asian_elephant_qc16.jpg",
        "Asian Elephant QC",
    )
    make_contact_sheet(
        [r for r in final_records if r["role"] == "african_elephant"],
        labels_map,
        QC_DIR / "african_elephant_qc16.jpg",
        "African Elephant QC",
    )
    make_contact_sheet(
        [r for r in final_records if r["contains_elephant"] == "false"],
        labels_map,
        QC_DIR / "negatives_qc16.jpg",
        "WCS Negatives QC",
    )

    total_bytes = sum(r["bytes"] for r in ok)
    report = {
        "official_page": OFFICIAL_PAGE,
        "license": LICENSE,
        "base_url": BASE_URL,
        "seed": SEED,
        "selected_counts": dict(Counter(r["role"] for r in selected)),
        "downloaded_or_cached": len(ok),
        "failed_downloads": failed,
        "total_downloaded_bytes": total_bytes,
        "total_downloaded_mb": round(total_bytes / (1024 * 1024), 2),
        "qc_excluded": qc_excluded,
        "leakage": leakage,
        "final_counts": dict(Counter(r["role"] for r in final_records)),
        "final_official_split_counts": dict(Counter(r["original_split"] for r in final_records)),
    }
    (ML_DIR / "results/wcs_download_report.json").write_text(json.dumps(report, indent=2) + "\n")
    (ML_DIR / "results/wcs_verified_records.json").write_text(
        json.dumps(final_records, indent=2) + "\n"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "failed_downloads"}, indent=2))


if __name__ == "__main__":
    main()
