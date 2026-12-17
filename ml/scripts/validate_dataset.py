"""Validate single-class YOLO labels, manifest coverage and split leakage."""

import argparse
import csv
import hashlib
import math
from pathlib import Path, PurePosixPath

from PIL import Image

if __package__:
    from .manifest import DEFAULT_MANIFEST, read_manifest
else:
    from manifest import DEFAULT_MANIFEST, read_manifest

SPLITS = ("train", "val", "test")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def label_errors(label: Path, class_ids: set[int] | None = None) -> tuple[list[str], int]:
    class_ids = {0} if class_ids is None else class_ids
    errors = []
    try:
        lines = label.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        return [
            f"{label}: missing or unreadable label ({exc}); use an empty file for a reviewed negative"
        ], 0
    count = 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        count += 1
        try:
            parts = line.split()
            if len(parts) != 5 or not parts[0].isdigit() or int(parts[0]) not in class_ids:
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
                f"{label}:{number}: expected class in {sorted(class_ids)} x_center y_center width height, normalized and in bounds"
            )
    return errors, count


def validate_manifest(
    root: Path, manifest: Path, images: dict[str, int], *, source=None, raw=False
) -> list[str]:
    try:
        rows = read_manifest(manifest)
    except (OSError, ValueError, csv.Error) as exc:
        return [f"Manifest: {exc}"]
    if source is not None:
        rows = [row for row in rows if row["source"] == source]
    if raw:
        rows = [
            dict(row, split="val" if row["original_split"] == "valid" else row["original_split"])
            for row in rows
        ]
    errors = []
    if not rows:
        errors.append("Manifest: no records; dataset is not ready")
    identifiers, files, groups = set(), set(), {}
    # If even one unknown-site record cannot be assigned a documented subgroup
    # (via source_group or curated group_id), isolate the entire source.
    fallback_sources = {
        row["source"]
        for row in rows
        if row["site"] == "unknown"
        and row.get("source_group", "unknown") == "unknown"
        and row.get("group_id", "unknown") == "unknown"
    }
    for row in rows:
        name, split = row["file_name"], row["split"]
        context = f"Manifest record {row['id']}"
        if row["id"] in identifiers:
            errors.append(f"{context}: duplicate id")
        identifiers.add(row["id"])
        if name in files:
            errors.append(f"{context}: duplicate image path {name}")
        files.add(name)
        path = PurePosixPath(name)
        expected = (("valid" if split == "val" else split), "images") if raw else ("images", split)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or len(path.parts) < 3
            or path.parts[:2] != expected
            or path.as_posix() != name
            or path.suffix.lower() not in IMAGE_SUFFIXES
        ):
            errors.append(
                f"{context}: file_name must be images/{split}/<image.jpg|jpeg|png> without traversal"
            )
        elif not (root / name).resolve().is_relative_to(root):
            errors.append(f"{context}: image resolves outside dataset")
        elif name not in images:
            errors.append(f"{context}: missing image {name}")
        else:
            boxes = images[name]
            presence = row["contains_elephant"]
            if presence == "unknown":
                errors.append(f"{context}: contains_elephant is unknown; review annotation")
            elif (presence == "true") != (boxes > 0):
                errors.append(f"{context}: contains_elephant contradicts label boxes")
        if row["contains_elephant"] == "false" and row["species"] not in {"none", "unknown"}:
            errors.append(f"{context}: negative image has elephant species")
        if row["contains_elephant"] == "true" and row["species"] == "none":
            errors.append(f"{context}: positive image has species=none")
        if (
            not raw
            and "annotation_status" in row
            and row["annotation_status"] not in {"reviewed", "curated"}
        ):
            errors.append(f"{context}: annotation_status must be reviewed")
        if row["site"] == "unknown" and row["source"] == "unknown":
            errors.append(
                f"{context}: unknown site and source; cannot verify source-group isolation"
            )
        if row["source"] in fallback_sources:
            key = ("source_fallback", row["source"])
            previous = groups.setdefault(key, split)
            if previous != split:
                errors.append(
                    f"{context}: source-group fallback {row['source']} appears in multiple splits "
                    f"({previous}, {split}); missing site/source_group requires source isolation"
                )
        # Every group must stay in one split; pairwise checks also enforce linked groups.
        # IDs are source-wide, not camera-local, so a multi-camera event remains intact.
        for field in (
            "site",
            "camera_id",
            "event_id",
            "video_id",
            "source_group",
            "group_id",
            "original_sha256",
        ):
            value = row.get(field, "unknown")
            if value == "unknown":
                continue
            if field in {"original_sha256", "group_id"}:
                if field == "original_sha256" and (
                    len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
                ):
                    errors.append(f"{context}: invalid original_sha256")
                    continue
                key = (field, value)  # hashes and curated groups must agree even across sources
            else:
                key = (field, row["source"], value)
            previous = groups.setdefault(key, split)
            if previous != split:
                errors.append(
                    f"{context}: {field} {value} appears in multiple splits ({previous}, {split})"
                )
    for name in sorted(images.keys() - files):
        errors.append(f"{name}: image missing from manifest")
    return errors


def validate(
    root: Path,
    manifest: Path | None = None,
    *,
    raw=False,
    source=None,
    splits: tuple[str, ...] = SPLITS,
) -> list[str]:
    """Keep validate(root) compatible with existing training; pass manifest for group checks."""
    root = root.resolve()
    errors, hashes, images = [], {}, {}
    class_ids = {0}
    if raw:
        import yaml

        try:
            config = yaml.safe_load((root / "data.yaml").read_text())
            names = config["names"]
            class_ids = (
                set(range(len(names))) if isinstance(names, list) else {int(key) for key in names}
            )
            if class_ids != set(range(int(config["nc"]))):
                raise ValueError("nc and names disagree")
        except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
            return [f"Invalid raw data.yaml: {exc}"]
    for split in splits:
        raw_split = "valid" if split == "val" else split
        image_dir = root / raw_split / "images" if raw else root / "images" / split
        label_dir = root / raw_split / "labels" if raw else root / "labels" / split
        paths = sorted(
            path for path in image_dir.rglob("*") if path.suffix.lower() in IMAGE_SUFFIXES
        )
        if not paths:
            errors.append(f"{split}: no images")
        stems = set()
        for image in paths:
            relative = image.relative_to(image_dir)
            stem = relative.with_suffix("").as_posix()
            if stem in stems:
                errors.append(f"{image}: duplicate stem gives ambiguous label mapping")
            stems.add(stem)
            if not image.resolve().is_relative_to(root):
                errors.append(f"{image}: image resolves outside dataset")
                continue
            try:
                with image.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if digest in hashes:
                    errors.append(f"Exact duplicate image: {image} and {hashes[digest]}")
                hashes[digest] = image
                with Image.open(image) as decoded:
                    decoded.verify()
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                errors.append(f"{image}: unreadable image ({exc})")
            label = label_dir / relative.with_suffix(".txt")
            if not label.resolve().is_relative_to(root):
                errors.append(f"{label}: label resolves outside dataset")
                count = 0
            else:
                problems, count = label_errors(label, class_ids)
                errors.extend(problems)
            images[image.relative_to(root).as_posix()] = count
        for label in sorted(label_dir.rglob("*.txt")):
            if label.relative_to(label_dir).with_suffix("").as_posix() not in stems:
                errors.append(f"{label}: orphan label")
    if manifest is not None:
        errors.extend(validate_manifest(root, manifest, images, source=source, raw=raw))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--layout", choices=("suchana", "roboflow"), default="suchana")
    parser.add_argument("--source", help="Select one source from a multi-source inventory manifest")
    parser.add_argument("--report", type=Path, help="Save all errors as JSON")
    parser.add_argument(
        "--files-only",
        action="store_true",
        help="Legacy file/label checks only; does NOT certify group isolation",
    )
    parser.add_argument(
        "--allow-missing-test",
        action="store_true",
        help="Validate train/val pool only and report missing external test split as pending",
    )
    args = parser.parse_args()
    selected_splits = ("train", "val") if args.allow_missing_test else SPLITS
    problems = validate(
        args.dataset,
        None if args.files_only else args.manifest,
        raw=args.layout == "roboflow",
        source=args.source,
        splits=selected_splits,
    )
    if args.allow_missing_test:
        print("External test split: pending (WCS test set not yet downloaded).")
    if args.report:
        import json

        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps({"errors": problems, "error_count": len(problems)}, indent=2) + "\n"
        )
    for problem in problems[:20]:
        print(problem)
    if len(problems) > 20:
        print(f"... {len(problems) - 20} more issues; use --report for the full list")
    print(f"Validation: {len(problems)} issue(s).")
    print(
        "Unknown group metadata and near-duplicates require manual review; licence clearance is not automated."
    )
    if args.files_only:
        print("Files-only mode: manifest coverage and group leakage were NOT checked.")
    raise SystemExit(bool(problems))


if __name__ == "__main__":
    main()
