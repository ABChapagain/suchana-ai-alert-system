"""Reserve fresh WCS holdout locations and download v2 hard negatives, positives, and holdout."""

import csv
import hashlib
import json
import random
import sqlite3
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image, ImageDraw

if __package__:
    from .manifest import ML_DIR
    from .prepare_wcs_testset import (
        BASE_URL,
        ahash,
        convert_to_yolo,
        dhash,
        extract_bboxes_and_timestamps,
        sample_diverse,
    )
else:
    from manifest import ML_DIR
    from prepare_wcs_testset import (
        BASE_URL,
        ahash,
        convert_to_yolo,
        dhash,
        extract_bboxes_and_timestamps,
        sample_diverse,
    )

SEED = 2026
MAX_TOTAL_DOWNLOADS = 1500
WCS_META_DIR = ML_DIR / "data/external/wcs_metadata"
RAW_V2_DIR = ML_DIR / "data/raw/wcs_v2"
QC_DIR = ML_DIR / "results/v2_qc"


def download_to_v2(item: dict) -> dict:
    dest = RAW_V2_DIR / item["file_name"]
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
    for _ in range(3):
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
    return {**item, "status": "failed", "error": last_err}


def make_v2_contact_sheet(records: list[dict], labels_map: dict, out_path: Path, max_items: int = 16):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sample = records[:max_items]
    if not sample:
        return
    cols, cell_w, cell_h = 4, 280, 210
    rows = (len(sample) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (240, 240, 240))
    draw = ImageDraw.Draw(sheet)
    for idx, rec in enumerate(sample):
        x0, y0 = (idx % cols) * cell_w, (idx // cols) * cell_h
        with Image.open(RAW_V2_DIR / rec["file_name"]) as im:
            sheet.paste(im.convert("RGB").resize((cell_w - 10, cell_h - 30)), (x0 + 5, y0 + 22))
        for line in labels_map.get(rec["image_id"], []):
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
        draw.text((x0 + 5, y0 + 4), f"{rec['role']} ({rec['partition']}) loc:{rec['location']}", fill=(0, 0, 0))
    sheet.save(out_path, quality=85)


def main():
    rng = random.Random(SEED)
    test_rows = list(csv.DictReader((ML_DIR / "data/manifests/test_manifest.csv").open()))
    v1_locs = {r["site"].replace("wcs-loc-", "", 1) for r in test_rows}
    v1_seqs = {r["event_id"] for r in test_rows}

    db = sqlite3.connect(WCS_META_DIR / "metadata.sqlite")
    db.execute("CREATE TEMP TABLE v1_locs(loc TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO v1_locs VALUES (?)", [(loc,) for loc in v1_locs])
    db.execute("CREATE TEMP TABLE v1_seqs(seq TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO v1_seqs VALUES (?)", [(seq,) for seq in v1_seqs])

    base_filter = """
        i.corrupt = 0 AND i.file NOT LIKE 'humans/%'
        AND i.location NOT IN (SELECT loc FROM v1_locs)
        AND i.seq NOT IN (SELECT seq FROM v1_seqs)
    """

    def fetch_pos(split_cond: str = "") -> list[tuple]:
        return db.execute(
            f"""
            SELECT DISTINCT i.id, i.file, i.seq, i.location, i.country, i.split, i.width, i.height
            FROM images i JOIN annotations a ON a.image_id = i.id
            WHERE a.category = 'loxodonta africana' AND {base_filter} {split_cond}
              AND EXISTS (
                  SELECT 1 FROM boxes b
                  WHERE b.image_id = i.id AND b.category = 'loxodonta africana'
                    AND b.valid_box = 1 AND b.sequence_level = 0
              )
            ORDER BY i.location, i.seq, i.id
            """
        ).fetchall()

    def fetch_neg(category: str, extra: str = "") -> list[tuple]:
        return db.execute(
            f"""
            SELECT DISTINCT i.id, i.file, i.seq, i.location, i.country, i.split, i.width, i.height
            FROM images i JOIN annotations a ON a.image_id = i.id
            WHERE a.category = ? AND {base_filter} {extra}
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
            """,
            (category,),
        ).fetchall()

    # STEP 1: Reserve fresh independent holdout locations BEFORE selecting v2 train/val
    holdout_pos = sample_diverse(fetch_pos("AND i.split = 'val'"), 100, rng, max_per_seq=2)
    holdout_locs = {r[3] for r in holdout_pos}

    # Reserve additional disjoint locations for holdout negatives
    all_cattle = fetch_neg("bos taurus")
    all_buffalo = fetch_neg("syncerus caffer")
    all_eland = fetch_neg("tragelaphus oryx")
    all_rhino = fetch_neg("diceros bicornis")
    all_oryx = fetch_neg("oryx beisa")
    all_empty_idn = fetch_neg("empty", "AND i.country = 'idn'")
    all_empty_ken = fetch_neg("empty", "AND i.country = 'ken'")

    def reserve_locs(rows: list[tuple], n_locs: int) -> set[str]:
        locs = sorted({r[3] for r in rows if r[3] not in holdout_locs})
        rng.shuffle(locs)
        picked = set(locs[:n_locs])
        holdout_locs.update(picked)
        return picked

    h_cattle_locs = reserve_locs(all_cattle, 25)
    h_buffalo_locs = reserve_locs(all_buffalo, 20)
    h_eland_locs = reserve_locs(all_eland, 15)
    h_empty_idn_locs = reserve_locs(all_empty_idn, 40)
    h_empty_ken_locs = reserve_locs(all_empty_ken, 40)

    holdout_cattle = sample_diverse([r for r in all_cattle if r[3] in h_cattle_locs], 60, rng, max_per_seq=2)
    holdout_buffalo = sample_diverse([r for r in all_buffalo if r[3] in h_buffalo_locs], 50, rng, max_per_seq=2)
    holdout_eland = sample_diverse([r for r in all_eland if r[3] in h_eland_locs], 30, rng, max_per_seq=2)
    holdout_empty = sample_diverse([r for r in all_empty_idn if r[3] in h_empty_idn_locs], 75, rng, max_per_seq=1) + sample_diverse([r for r in all_empty_ken if r[3] in h_empty_ken_locs], 75, rng, max_per_seq=1)

    # STEP 2: Select v2 train/val from strictly remaining locations (NOT in v1_locs or holdout_locs)
    v2_pos = sample_diverse([r for r in fetch_pos("AND i.split = 'train'") if r[3] not in holdout_locs], 150, rng, max_per_seq=2)
    v2_cattle = sample_diverse([r for r in all_cattle if r[3] not in holdout_locs], 250, rng, max_per_seq=2)
    v2_buffalo = sample_diverse([r for r in all_buffalo if r[3] not in holdout_locs], 150, rng, max_per_seq=2)
    v2_empty = sample_diverse([r for r in all_empty_idn if r[3] not in holdout_locs], 125, rng, max_per_seq=1) + sample_diverse([r for r in all_empty_ken if r[3] not in holdout_locs], 125, rng, max_per_seq=1)
    v2_eland = sample_diverse([r for r in all_eland if r[3] not in holdout_locs], 40, rng, max_per_seq=2)
    v2_rhino = sample_diverse([r for r in all_rhino if r[3] not in holdout_locs], 30, rng, max_per_seq=2)
    v2_oryx = sample_diverse([r for r in all_oryx if r[3] not in holdout_locs], 30, rng, max_per_seq=2)

    db.close()

    batches = [
        ("v2_pool", "african_elephant", "african_elephant", "true", "loxodonta africana", v2_pos),
        ("v2_pool", "cattle", "none", "false", "bos taurus", v2_cattle),
        ("v2_pool", "buffalo", "none", "false", "syncerus caffer", v2_buffalo),
        ("v2_pool", "empty", "none", "false", "empty", v2_empty),
        ("v2_pool", "confusable_eland", "none", "false", "tragelaphus oryx", v2_eland),
        ("v2_pool", "confusable_rhino", "none", "false", "diceros bicornis", v2_rhino),
        ("v2_pool", "confusable_oryx", "none", "false", "oryx beisa", v2_oryx),
        ("v2_holdout", "african_elephant", "african_elephant", "true", "loxodonta africana", holdout_pos),
        ("v2_holdout", "cattle", "none", "false", "bos taurus", holdout_cattle),
        ("v2_holdout", "buffalo", "none", "false", "syncerus caffer", holdout_buffalo),
        ("v2_holdout", "empty", "none", "false", "empty", holdout_empty),
        ("v2_holdout", "confusable_eland", "none", "false", "tragelaphus oryx", holdout_eland),
    ]

    selected = []
    seen = set()
    for partition, role, sp, contains_ele, wcs_cat, rows in batches:
        for img_id, file_name, seq, loc, country, split, w, h in rows:
            if img_id in seen:
                continue
            seen.add(img_id)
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
                    "partition": partition,
                    "role": role,
                    "species": sp,
                    "contains_elephant": contains_ele,
                    "wcs_category": wcs_cat,
                }
            )

    assert len(selected) <= MAX_TOTAL_DOWNLOADS, f"Too many selected: {len(selected)}"
    print(f"Selected {len(selected)} images: {Counter((r['partition'], r['role']) for r in selected)}", flush=True)

    results = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for fut in as_completed([pool.submit(download_to_v2, item) for item in selected]):
            results.append(fut.result())

    ok = [r for r in results if r["status"] in {"downloaded", "cached"}]
    failed = [r for r in results if r["status"] == "failed"]
    print(f"Downloaded/cached: {len(ok)}, failed: {len(failed)}", flush=True)

    boxes_by_id, datetimes = extract_bboxes_and_timestamps({r["image_id"] for r in ok})

    # Cross-check against v1 train/val/test hashes
    rf_rows = list(csv.DictReader((ML_DIR / "data/manifests/processed_manifest.csv").open()))
    v1_sha = {r["sha256"] for r in rf_rows}
    v1_pix = {r["pixel_sha256"] for r in rf_rows}

    verified = []
    qc_excluded = []
    labels_map = {}
    for rec in sorted(ok, key=lambda r: (r["partition"], r["role"], r["image_id"])):
        rec["datetime"] = datetimes.get(rec["image_id"], "unknown")
        if rec["sha256"] in v1_sha:
            qc_excluded.append({"image_id": rec["image_id"], "reason": "exact_sha256_in_v1"})
            continue
        with Image.open(RAW_V2_DIR / rec["file_name"]) as im:
            rgb = im.convert("RGB")
            pix = hashlib.sha256(rgb.tobytes()).hexdigest()
            rec["pixel_sha256"] = pix
            rec["dhash"] = dhash(rgb)
            rec["ahash"] = ahash(rgb)
        if pix in v1_pix:
            qc_excluded.append({"image_id": rec["image_id"], "reason": "pixel_sha256_in_v1"})
            continue
        valid, lines, reason = convert_to_yolo(rec, boxes_by_id.get(rec["image_id"], []))
        if not valid:
            qc_excluded.append({"image_id": rec["image_id"], "reason": reason})
            continue
        rec["yolo_labels"] = lines
        labels_map[rec["image_id"]] = lines
        verified.append(rec)

    # Verify zero location/sequence overlap between v1_test, v2_pool, and v2_holdout
    pool_locs = {r["location"] for r in verified if r["partition"] == "v2_pool"}
    hold_locs = {r["location"] for r in verified if r["partition"] == "v2_holdout"}
    assert not (pool_locs & v1_locs), "v2_pool overlaps v1_test locations!"
    assert not (hold_locs & v1_locs), "v2_holdout overlaps v1_test locations!"
    assert not (pool_locs & hold_locs), "v2_pool overlaps v2_holdout locations!"

    make_v2_contact_sheet([r for r in verified if r["partition"] == "v2_pool" and r["role"] == "african_elephant"], labels_map, QC_DIR / "v2_pool_elephants_qc16.jpg")
    make_v2_contact_sheet([r for r in verified if r["partition"] == "v2_pool" and r["role"] == "cattle"], labels_map, QC_DIR / "v2_pool_cattle_qc16.jpg")
    make_v2_contact_sheet([r for r in verified if r["partition"] == "v2_pool" and r["role"] == "buffalo"], labels_map, QC_DIR / "v2_pool_buffalo_qc16.jpg")
    make_v2_contact_sheet([r for r in verified if r["partition"] == "v2_holdout"], labels_map, QC_DIR / "v2_holdout_sample16.jpg")

    total_bytes = sum(r["bytes"] for r in ok)
    report = {
        "seed": SEED,
        "downloaded_or_cached": len(ok),
        "failed_count": len(failed),
        "total_downloaded_mb": round(total_bytes / (1024 * 1024), 2),
        "qc_excluded": qc_excluded,
        "v2_pool_counts": dict(Counter(r["role"] for r in verified if r["partition"] == "v2_pool")),
        "v2_holdout_counts": dict(Counter(r["role"] for r in verified if r["partition"] == "v2_holdout")),
        "v2_pool_locations": len(pool_locs),
        "v2_holdout_locations": len(hold_locs),
    }
    (ML_DIR / "results/v2_wcs_download_report.json").write_text(json.dumps(report, indent=2) + "\n")
    (ML_DIR / "results/v2_wcs_verified_records.json").write_text(json.dumps(verified, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
