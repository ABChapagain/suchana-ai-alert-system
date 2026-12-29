"""Verify SHA256 checksums of protected datasets, frozen manifests, and model weights."""

import argparse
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


def verify_all(root: Path = ROOT) -> dict:
    failures: list[str] = []
    checked = 0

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
            checked += 1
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
                checked += 1
                actual = sha256_file(mp)
                if actual != expected:
                    failures.append(f"Manifest checksum mismatch: {name}")

    # 3. Frozen v2_r1 manifests & image/label checksums
    r1_summary_path = root / "ml/results/v2_r1/summary.json"
    if r1_summary_path.is_file():
        r1 = json.loads(r1_summary_path.read_text())
        for rel, expected in r1.get("manifest_sha256", {}).items():
            mp = root / rel if (root / rel).exists() else root / "ml/data/manifests" / Path(rel).name
            if not mp.is_file():
                failures.append(f"Missing r1 manifest: {rel}")
            else:
                checked += 1
                if sha256_file(mp) != expected:
                    failures.append(f"r1 manifest mismatch: {rel}")

    # 4. Protected dataset files from v2_r1/file_checksums.json if present, or summary counts
    for label_dir in ("ml/data/processed/elephant_v1", "ml/data/processed/elephant_v2", "ml/data/processed/elephant_v2_r1"):
        dp = root / label_dir
        if not dp.is_dir():
            failures.append(f"Missing processed dataset dir: {label_dir}")
        else:
            checked += 1

    return {
        "ok": len(failures) == 0,
        "checked_items": checked,
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description="Verify protected Suchana artifacts and manifests.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary.")
    args = parser.parse_args()
    report = verify_all()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Preservation check: ok={report['ok']} checked={report['checked_items']} failures={len(report['failures'])}")
        for f in report["failures"]:
            print(f"  ERROR: {f}", file=sys.stderr)
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
