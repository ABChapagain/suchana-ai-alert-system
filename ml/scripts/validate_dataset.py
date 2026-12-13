"""Validate single-class YOLO labels and exact duplicate leakage before training."""

import argparse
import hashlib
import math
from pathlib import Path

from PIL import Image


def validate(root: Path) -> list[str]:
    errors, hashes = [], {}
    for split in ("train", "val", "test"):
        images = [
            path
            for path in (root / "images" / split).glob("*")
            if path.suffix.lower() in {".jpg", ".jpeg", ".png"}
        ]
        if not images:
            errors.append(f"{split}: no images")
        stems = set()
        for image in images:
            if image.stem in stems:
                errors.append(f"{image}: duplicate stem gives ambiguous label mapping")
            stems.add(image.stem)
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            if digest in hashes:
                errors.append(f"Exact duplicate image: {image} and {hashes[digest]}")
            hashes[digest] = image
            try:
                with Image.open(image) as decoded:
                    decoded.verify()
            except OSError:
                errors.append(f"{image}: unreadable image")
            label = root / "labels" / split / f"{image.stem}.txt"
            if not label.exists():
                errors.append(f"{label}: missing; use an empty file for a reviewed negative image")
                continue
            for number, line in enumerate(label.read_text().splitlines(), 1):
                try:
                    parts = line.split()
                    if len(parts) != 5 or parts[0] != "0":
                        raise ValueError
                    x, y, width, height = map(float, parts[1:])
                    if not all(math.isfinite(value) for value in (x, y, width, height)):
                        raise ValueError
                    if not 0 < width <= 1 or not 0 < height <= 1:
                        raise ValueError
                    if not (
                        0 <= x - width / 2 <= x + width / 2 <= 1
                        and 0 <= y - height / 2 <= y + height / 2 <= 1
                    ):
                        raise ValueError
                except ValueError:
                    errors.append(
                        f"{label}:{number}: expected 0 x_center y_center width height, normalized and in bounds"
                    )
        for label in (root / "labels" / split).glob("*.txt"):
            if label.stem not in stems:
                errors.append(f"{label}: orphan label")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    problems = validate(args.dataset.resolve())
    for problem in problems:
        print(problem)
    print(
        f"Validation: {len(problems)} issue(s). Near-duplicate/group leakage requires manual review."
    )
    raise SystemExit(bool(problems))
