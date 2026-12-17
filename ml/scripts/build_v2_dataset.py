"""Build elephant_v2 dataset with WCS hard negatives, subsampled broadcast sequence, and fresh holdout."""

import csv
import hashlib
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from .manifest import ML_DIR, read_manifest
else:
    from manifest import ML_DIR, read_manifest

SEED = 2026
V1_ROOT = ML_DIR / "data/processed/elephant_v1"
V2_ROOT = ML_DIR / "data/processed/elephant_v2"
RAW_V2_DIR = ML_DIR / "data/raw/wcs_v2"
MANIFEST_DIR = ML_DIR / "data/manifests"
SUBSAMPLE_STEP = 8
BROADCAST_GROUP_ID = "g-064c4423ef2c3913"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if V2_ROOT.exists():
        shutil.rmtree(V2_ROOT)
    for split in ("train", "val", "test"):
        (V2_ROOT / "images" / split).mkdir(parents=True, exist_ok=True)
        (V2_ROOT / "labels" / split).mkdir(parents=True, exist_ok=True)

    v1_train = read_manifest(MANIFEST_DIR / "train_manifest.csv")
    v1_val = read_manifest(MANIFEST_DIR / "val_manifest.csv")
    v1_rf = {r["id"]: r for r in v1_train + v1_val}
    fieldnames = list(v1_rf[next(iter(v1_rf))].keys())
    for extra in ("datetime", "wcs_role"):
        if extra not in fieldnames:
            fieldnames.append(extra)

    # Identify 40 distinct val images involved in the 50 cross-split uncertain pairs
    uncertain_rows = list(csv.DictReader((ML_DIR / "results/uncertain_near_duplicate_pairs.csv").open()))
    high_risk_val_ids = set()
    for u in uncertain_rows:
        la, ra = v1_rf[u["left_id"]], v1_rf[u["right_id"]]
        if la["split"] != ra["split"]:
            high_risk_val_ids.add(la["id"] if la["split"] == "val" else ra["id"])

    # Deterministic 1-in-8 temporal subsampling of the 984-image broadcast sequence
    broadcast_rows = sorted(
        [r for r in v1_train if r["group_id"] == BROADCAST_GROUP_ID],
        key=lambda r: (r.get("filename_original_candidate", ""), r["id"]),
    )
    kept_broadcast = {r["id"] for idx, r in enumerate(broadcast_rows) if idx % SUBSAMPLE_STEP == 0}

    exclusions = []
    v2_train_rows = []
    v2_val_rows = []

    for r in v1_train + v1_val:
        rid = r["id"]
        split = r["split"]
        if r["group_id"] == BROADCAST_GROUP_ID and rid not in kept_broadcast:
            exclusions.append({"id": rid, "split": split, "source": r["source"], "reason": f"temporal_subsample_1_of_{SUBSAMPLE_STEP}"})
            continue
        if split == "val" and rid in high_risk_val_ids:
            exclusions.append({"id": rid, "split": split, "source": r["source"], "reason": "quarantined_cross_split_uncertain_pair"})
            continue

        src_img = V1_ROOT / r["file_name"]
        src_lbl = V1_ROOT / r["file_name"].replace("images/", "labels/", 1)
        src_lbl = src_lbl.with_suffix(".txt")
        dst_img = V2_ROOT / r["file_name"]
        dst_lbl = (V2_ROOT / r["file_name"].replace("images/", "labels/", 1)).with_suffix(".txt")
        shutil.copy2(src_img, dst_img)
        shutil.copy2(src_lbl, dst_lbl)

        row = {k: r.get(k, "unknown") for k in fieldnames}
        row["dataset_version"] = "elephant_v2"
        row["source_root"] = "data/processed/elephant_v2"
        if row.get("wcs_role", "unknown") == "unknown":
            row["wcs_role"] = "roboflow_negative" if row["contains_elephant"] == "false" else "roboflow_elephant"
        if split == "train":
            v2_train_rows.append(row)
        else:
            v2_val_rows.append(row)

    # Split WCS v2_pool by location into v2 train (~80%) and val (~20%), stratified by role
    wcs_verified = json.loads((ML_DIR / "results/v2_wcs_verified_records.json").read_text())
    pool_records = [r for r in wcs_verified if r["partition"] == "v2_pool"]
    holdout_records = [r for r in wcs_verified if r["partition"] == "v2_holdout"]

    rng = random.Random(SEED)
    by_loc = defaultdict(list)
    for r in pool_records:
        by_loc[r["location"]].append(r)

    # Assign each location to its primary role for balanced val allocation
    by_role_locs = defaultdict(list)
    for loc, recs in sorted(by_loc.items()):
        primary_role = Counter(r["role"] for r in recs).most_common(1)[0][0]
        by_role_locs[primary_role].append(loc)

    loc_split = {}
    for _role, locs in sorted(by_role_locs.items()):
        rng.shuffle(locs)
        n_val = max(1, round(len(locs) * 0.20))
        for idx, loc in enumerate(locs):
            loc_split[loc] = "val" if idx < n_val else "train"

    def make_wcs_row(rec: dict, split: str) -> dict:
        img_id = rec["image_id"]
        src_img = RAW_V2_DIR / rec["file_name"]
        dst_img = V2_ROOT / f"images/{split}/{img_id}.jpg"
        dst_lbl = V2_ROOT / f"labels/{split}/{img_id}.txt"
        shutil.copy2(src_img, dst_img)
        lines = rec.get("yolo_labels", [])
        dst_lbl.write_text("\n".join(lines) + ("\n" if lines else ""))

        loc_id = f"wcs-loc-{rec['location']}"
        row = {k: "unknown" for k in fieldnames}
        row.update(
            {
                "id": img_id,
                "file_name": f"images/{split}/{img_id}.jpg",
                "source": "lila/wcs-camera-traps",
                "source_url": "https://lila.science/datasets/wcscameratraps",
                "license": "CDLA-Permissive",
                "species": rec["species"],
                "country": rec["country"] or "unknown",
                "site": loc_id,
                "camera_id": "unknown",
                "event_id": rec["sequence_id"] or "unknown",
                "time_of_day": "unknown",
                "condition": rec["role"] if rec["contains_elephant"] == "false" else "unknown",
                "infrared": "unknown",
                "contains_elephant": rec["contains_elephant"],
                "split": split,
                "original_class": rec["wcs_category"],
                "target_class": "elephant" if rec["contains_elephant"] == "true" else "none",
                "original_split": rec["original_split"],
                "final_split": split,
                "source_root": "data/processed/elephant_v2",
                "upstream_source_url": "https://lila.science/datasets/wcscameratraps",
                "source_version": "wcs_20220205",
                "original_class_ids": "90" if rec["role"] == "african_elephant" else "none",
                "annotation_count": str(len(lines)),
                "annotation_status": "reviewed",
                "label_validation": "valid",
                "sha256": rec["sha256"],
                "pixel_sha256": rec["pixel_sha256"],
                "source_group": loc_id,
                "video_id": "unknown",
                "filename_sequence_candidate": "unknown",
                "filename_original_candidate": Path(rec["file_name"]).name,
                "metadata_basis": "official WCS LILA BC JSON metadata and bbox QC",
                "thermal": "unknown",
                "zip_file": "wcs-unzipped",
                "raw_file_name": rec["file_name"],
                "raw_source_root": "data/raw/wcs_v2",
                "group_id": loc_id,
                "annotation_review_scope": "verified WCS image-level bboxes and negatives",
                "dataset_version": "elephant_v2",
                "datetime": rec.get("datetime", "unknown") or "unknown",
                "wcs_role": rec["role"],
            }
        )
        return row

    for rec in pool_records:
        sp = loc_split[rec["location"]]
        row = make_wcs_row(rec, sp)
        if sp == "train":
            v2_train_rows.append(row)
        else:
            v2_val_rows.append(row)

    v2_test_rows = [make_wcs_row(rec, "test") for rec in holdout_records]
    all_v2 = v2_train_rows + v2_val_rows + v2_test_rows

    def write_csv(path: Path, rows: list[dict], cols: list[str]):
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=cols, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    write_csv(MANIFEST_DIR / "v2_train_manifest.csv", v2_train_rows, fieldnames)
    write_csv(MANIFEST_DIR / "v2_val_manifest.csv", v2_val_rows, fieldnames)
    write_csv(MANIFEST_DIR / "v2_test_manifest.csv", v2_test_rows, fieldnames)
    write_csv(MANIFEST_DIR / "v2_processed_manifest.csv", all_v2, fieldnames)
    write_csv(ML_DIR / "results/v2_exclusions.csv", exclusions, ["id", "split", "source", "reason"])

    (V2_ROOT / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: elephant\n"
    )

    hashes = {
        name: file_sha256(MANIFEST_DIR / name)
        for name in (
            "v2_train_manifest.csv",
            "v2_val_manifest.csv",
            "v2_test_manifest.csv",
            "v2_processed_manifest.csv",
        )
    }
    summary = {
        "dataset_version": "elephant_v2",
        "seed": SEED,
        "splits": dict(Counter(r["split"] for r in all_v2)),
        "exclusions": dict(Counter(e["reason"] for e in exclusions)),
        "train_roles": dict(Counter(r["wcs_role"] for r in v2_train_rows)),
        "val_roles": dict(Counter(r["wcs_role"] for r in v2_val_rows)),
        "test_roles": dict(Counter(r["wcs_role"] for r in v2_test_rows)),
        "species_counts": {
            sp: dict(Counter(r["species"] for r in rows))
            for sp, rows in (("train", v2_train_rows), ("val", v2_val_rows), ("test", v2_test_rows))
        },
        "wcs_locations": {
            sp: len({r["site"] for r in rows if r["source"] == "lila/wcs-camera-traps"})
            for sp, rows in (("train", v2_train_rows), ("val", v2_val_rows), ("test", v2_test_rows))
        },
        "wcs_sequences": {
            sp: len({r["event_id"] for r in rows if r["source"] == "lila/wcs-camera-traps"})
            for sp, rows in (("train", v2_train_rows), ("val", v2_val_rows), ("test", v2_test_rows))
        },
        "manifest_sha256": hashes,
    }
    (ML_DIR / "results/v2_dataset_manifest_hashes.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
