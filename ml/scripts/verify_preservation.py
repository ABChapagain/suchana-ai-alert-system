"""Verify SHA256 checksums of protected weights, frozen manifests, and individual dataset files."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_all(root: Path = ROOT, *, check_files: bool = True) -> dict:
    failures: list[str] = []
    checked_weights = 0
    checked_manifests = 0
    checked_labels = 0
    checked_images = 0
    checked_artifacts = 0

    # 1. Verified model weights
    expected_weights = {
        "ml/models/elephant_v2/weights/best.pt": "f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d",
        "detector/model/yolo11n.pt": "0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1",
    }
    for rel, expected in expected_weights.items():
        p = root / rel
        if not p.is_file():
            failures.append(f"Missing weight file: {rel}")
        else:
            checked_weights += 1
            actual = sha256_file(p)
            if actual != expected:
                failures.append(f"Checksum mismatch for {rel}: {actual} != {expected}")

    # 2. Frozen v1 & v2 manifests
    for hash_file in (
        "ml/results/final_dataset_manifest_hashes.json",
        "ml/results/v2_dataset_manifest_hashes.json",
    ):
        hp = root / hash_file
        if not hp.is_file():
            failures.append(f"Missing manifest hash index: {hash_file}")
            continue
        data = json.loads(hp.read_text())
        for name, expected in data.get("manifest_sha256", {}).items():
            mp = root / "ml/data/manifests" / name
            if not mp.is_file():
                failures.append(f"Missing manifest: {mp}")
            else:
                checked_manifests += 1
                if sha256_file(mp) != expected:
                    failures.append(f"Manifest checksum mismatch: {name}")

    # 3. Frozen v2_r1 manifests
    r1_summary_path = root / "ml/results/v2_r1/summary.json"
    if r1_summary_path.is_file():
        r1 = json.loads(r1_summary_path.read_text())
        for rel, expected in r1.get("manifest_sha256", {}).items():
            mp = root / rel if (root / rel).exists() else root / "ml/data/manifests" / Path(rel).name
            if not mp.is_file():
                failures.append(f"Missing r1 manifest: {rel}")
            else:
                checked_manifests += 1
                if sha256_file(mp) != expected:
                    failures.append(f"r1 manifest mismatch: {rel}")

    # 4. Historical evaluation artifacts presence
    for rel in (
        "ml/results/comparison/COMPARISON.md",
        "ml/results/comparison/baseline_vs_custom.json",
        "ml/results/comparison_v2/COMPARISON.md",
        "ml/results/comparison_v2/subgroup_metrics.json",
        "ml/models/elephant_v1/MODEL_CARD.md",
        "ml/models/elephant_v2/MODEL_CARD.md",
    ):
        if not (root / rel).is_file():
            failures.append(f"Missing historical artifact: {rel}")
        else:
            checked_artifacts += 1

    # 5. Individual protected label & image file checksums
    if check_files:
        label_ck_path = root / "ml/results/v2_r1/label_checksums.json"
        r1_root = root / "ml/data/processed/elephant_v2_r1"
        if label_ck_path.is_file() and r1_root.is_dir():
            label_cks = json.loads(label_ck_path.read_text())
            for rel, expected in label_cks.items():
                lp = r1_root / rel
                if not lp.is_file():
                    failures.append(f"Missing r1 label: {rel}")
                else:
                    checked_labels += 1
                    if sha256_file(lp) != expected:
                        failures.append(f"Label checksum mismatch: {rel}")

        r1_manifest = root / "ml/data/manifests/v2_r1_processed_manifest.csv"
        if r1_manifest.is_file() and r1_root.is_dir():
            with r1_manifest.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    split = row.get("final_split") or row.get("split")
                    rel_img = row.get("file_name") or row.get("relative_path") or row.get("image_path")
                    expected_sha = row.get("sha256")
                    if not rel_img or not expected_sha:
                        continue
                    ip = r1_root / rel_img
                    if not ip.is_file() and split:
                        ip = r1_root / "images" / split / Path(rel_img).name
                    if not ip.is_file():
                        failures.append(f"Missing r1 image: {rel_img}")
                    else:
                        checked_images += 1
                        if sha256_file(ip) != expected_sha:
                            failures.append(f"Image checksum mismatch: {rel_img}")

    return {
        "ok": len(failures) == 0,
        "checked_weights": checked_weights,
        "checked_manifests": checked_manifests,
        "checked_artifacts": checked_artifacts,
        "checked_labels": checked_labels,
        "checked_images": checked_images,
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description="Verify protected Suchana artifacts and datasets.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary.")
    parser.add_argument("--fast", action="store_true", help="Skip individual image/label file hashing.")
    args = parser.parse_args()
    report = verify_all(check_files=not args.fast)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Preservation check: ok={report['ok']} weights={report['checked_weights']} "
            f"manifests={report['checked_manifests']} artifacts={report['checked_artifacts']} "
            f"labels={report['checked_labels']} images={report['checked_images']} "
            f"failures={len(report['failures'])}"
        )
        for f in report["failures"][:20]:
            print(f"  ERROR: {f}", file=sys.stderr)
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
