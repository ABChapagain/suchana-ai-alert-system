"""Populate elephant_v1 test split from verified WCS records and freeze final manifests."""

import csv
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

if __package__:
    from .manifest import ML_DIR, read_manifest
else:
    from manifest import ML_DIR, read_manifest

PROCESSED_ROOT = ML_DIR / "data/processed/elephant_v1"
RAW_WCS_DIR = ML_DIR / "data/raw/wcs"
MANIFEST_DIR = ML_DIR / "data/manifests"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    verified = json.loads((ML_DIR / "results/wcs_verified_records.json").read_text())
    test_img_dir = PROCESSED_ROOT / "images/test"
    test_lbl_dir = PROCESSED_ROOT / "labels/test"
    if test_img_dir.exists():
        shutil.rmtree(test_img_dir)
    if test_lbl_dir.exists():
        shutil.rmtree(test_lbl_dir)
    test_img_dir.mkdir(parents=True, exist_ok=True)
    test_lbl_dir.mkdir(parents=True, exist_ok=True)

    train_rows = read_manifest(MANIFEST_DIR / "train_manifest.csv")
    val_rows = read_manifest(MANIFEST_DIR / "val_manifest.csv")
    fieldnames = list(train_rows[0].keys())
    for extra in ("datetime", "wcs_role"):
        if extra not in fieldnames:
            fieldnames.append(extra)

    test_rows = []
    for rec in verified:
        img_id = rec["image_id"]
        src_img = RAW_WCS_DIR / rec["file_name"]
        dst_img = test_img_dir / f"{img_id}.jpg"
        dst_lbl = test_lbl_dir / f"{img_id}.txt"
        shutil.copy2(src_img, dst_img)
        lines = rec.get("yolo_labels", [])
        dst_lbl.write_text("\n".join(lines) + ("\n" if lines else ""))

        loc_id = f"wcs-loc-{rec['location']}"
        row = {k: "unknown" for k in fieldnames}
        row.update(
            {
                "id": img_id,
                "file_name": f"images/test/{img_id}.jpg",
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
                "split": "test",
                "original_class": rec["wcs_category"],
                "target_class": "elephant" if rec["contains_elephant"] == "true" else "none",
                "original_split": rec["original_split"],
                "final_split": "test",
                "source_root": "data/processed/elephant_v1",
                "upstream_source_url": "https://lila.science/datasets/wcscameratraps",
                "source_version": "wcs_20220205",
                "original_class_ids": (
                    "149"
                    if rec["role"] == "asian_elephant"
                    else "90"
                    if rec["role"] == "african_elephant"
                    else "none"
                ),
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
                "raw_source_root": "data/raw/wcs",
                "group_id": loc_id,
                "annotation_review_scope": "verified WCS image-level bboxes and negatives",
                "dataset_version": "elephant_v1",
                "datetime": rec.get("datetime", "unknown") or "unknown",
                "wcs_role": rec["role"],
            }
        )
        test_rows.append(row)

    def normalize_row(r: dict) -> dict:
        out = {k: r.get(k, "unknown") for k in fieldnames}
        return out

    all_rows = [normalize_row(r) for r in train_rows + val_rows] + test_rows

    def write_csv(path: Path, rows: list[dict]):
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    write_csv(MANIFEST_DIR / "test_manifest.csv", test_rows)
    write_csv(MANIFEST_DIR / "processed_manifest.csv", all_rows)

    (PROCESSED_ROOT / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: elephant\n"
    )

    hashes = {
        name: file_sha256(MANIFEST_DIR / name)
        for name in (
            "train_manifest.csv",
            "val_manifest.csv",
            "test_manifest.csv",
            "processed_manifest.csv",
        )
    }
    summary = {
        "dataset_version": "elephant_v1",
        "splits": dict(Counter(r["split"] for r in all_rows)),
        "test_roles": dict(Counter(r["wcs_role"] for r in test_rows)),
        "test_wcs_locations": len({r["site"] for r in test_rows}),
        "test_wcs_sequences": len({r["event_id"] for r in test_rows}),
        "manifest_sha256": hashes,
    }
    (ML_DIR / "results/final_dataset_manifest_hashes.json").write_text(
        json.dumps(summary, indent=2) + "\n"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
