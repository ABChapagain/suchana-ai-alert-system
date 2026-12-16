"""Read-only source inspection; extract safely, inventory and flag duplicates. Never train."""

import argparse
import csv
import hashlib
import json
import math
import re
import stat
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import yaml
from PIL import Image, ImageOps

if __package__:
    from .dataset_summary import summarize
    from .manifest import FIELDS, ML_DIR, read_manifest
    from .validate_dataset import IMAGE_SUFFIXES, label_errors
else:
    from dataset_summary import summarize
    from manifest import FIELDS, ML_DIR, read_manifest
    from validate_dataset import IMAGE_SUFFIXES, label_errors

PROJECTS = {
    "elephant-detection-cxnt1-s0fqn": (
        "elephant_main",
        "https://universe.roboflow.com/roboflow-universe-projects/elephant-detection-cxnt1",
    ),
    "elephants-0e4tp-vdnfo": (
        "asian_african",
        "https://universe.roboflow.com/dikshita/elephants-0e4tp",
    ),
    "elephant-in-night-uebd3": (
        "night",
        "https://universe.roboflow.com/thai-elephant-dataset/elephant-in-night",
    ),
}
EXTRAS = (
    "source_root",
    "upstream_source_url",
    "source_version",
    "original_class_ids",
    "annotation_count",
    "annotation_status",
    "label_validation",
    "sha256",
    "pixel_sha256",
    "source_group",
    "video_id",
    "filename_sequence_candidate",
    "filename_original_candidate",
    "metadata_basis",
    "thermal",
    "zip_file",
)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def safe_extract(archive: Path, destination: Path):
    """Verify all paths/duplicate entries before writes. Existing files must match exactly."""
    members, repeated = {}, []
    with ZipFile(archive) as z:
        for info in z.infolist():
            name = PurePosixPath(info.filename)
            target = destination / info.filename
            if (
                name.is_absolute()
                or ".." in name.parts
                or "\\" in info.filename
                or not target.resolve().is_relative_to(destination.resolve())
                or stat.S_ISLNK(info.external_attr >> 16)
            ):
                raise ValueError(f"Unsafe ZIP member: {info.filename}")
            if info.is_dir():
                continue
            digest = hashlib.sha256(z.read(info)).hexdigest()
            if info.filename in members:
                if digest != members[info.filename][1]:
                    raise ValueError(f"Conflicting repeated ZIP member: {info.filename}")
                repeated.append(info.filename)
            else:
                members[info.filename] = (info, digest)
            if target.exists() and (not target.is_file() or sha256(target) != digest):
                raise ValueError(f"Refusing to overwrite raw file: {target}")
        for name, (info, _) in members.items():
            target = destination / name
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(z.read(info))
    return {"unique_files": len(members), "identical_repeated_members": repeated}


def fingerprints(image):
    """64-bit difference and average hashes, invariant to small exposure/size changes."""
    gray = ImageOps.grayscale(image)
    small = list(gray.resize((9, 8), Image.Resampling.LANCZOS).tobytes())
    difference = sum(
        (small[y * 9 + x] > small[y * 9 + x + 1]) << (y * 8 + x) for y in range(8) for x in range(8)
    )
    pixels = list(gray.resize((8, 8), Image.Resampling.LANCZOS).tobytes())
    mean = sum(pixels) / len(pixels)
    average = sum((value > mean) << index for index, value in enumerate(pixels))
    return difference, average


def image_details(path):
    with Image.open(path) as original:
        rgb = original.convert("RGB")
        digest = hashlib.sha256(
            f"{rgb.width}x{rgb.height}:RGB:".encode() + rgb.tobytes()
        ).hexdigest()
        # Central 80% crop is only a lightweight candidate screen, not exhaustive crop matching.
        crop = rgb.crop(
            (rgb.width // 10, rgb.height // 10, rgb.width * 9 // 10, rgb.height * 9 // 10)
        )
        variants = [
            fingerprints(item) for item in (rgb, ImageOps.mirror(rgb), crop, ImageOps.mirror(crop))
        ]
        return digest, variants


def filename_candidates(name):
    base = re.split(r"\.rf\.", Path(name).stem)[0]
    # These are filename hypotheses, not verified video/event metadata.
    match = re.match(r"(.+?_mp4)[-_]\d+", base) or re.match(r"(yt-.+)-\d+_", base)
    return base, match.group(1) if match else "unknown"


def annotation_audit(root, class_ids):
    """Describe original rows without clipping, converting or otherwise fixing them."""
    formats, problems, classes = Counter(), [], Counter()
    for label in sorted(root.rglob("labels/*.txt")):
        for line_number, line in enumerate(label.read_text().splitlines(), 1):
            if not line.strip():
                continue
            parts, reasons = line.split(), []
            if not parts[0].isdigit() or int(parts[0]) not in class_ids:
                reasons.append("invalid_class_id")
            else:
                classes[parts[0]] += 1
            kind = (
                "box"
                if len(parts) == 5
                else "polygon_candidate"
                if len(parts) >= 7 and len(parts) % 2 == 1
                else "malformed"
            )
            formats[kind] += 1
            if kind != "box":
                reasons.append(kind)
            try:
                values = list(map(float, parts[1:]))
                if not all(math.isfinite(v) for v in values):
                    reasons.append("nonfinite")
                elif not all(0 <= v <= 1 for v in values):
                    reasons.append("coordinate_outside_0_1")
                if kind == "box":
                    x, y, w, h = values
                    if w <= 0 or h <= 0:
                        reasons.append("nonpositive_size")
                    excess = max(0, w / 2 - x, h / 2 - y, x + w / 2 - 1, y + h / 2 - 1)
                    if excess > 0:
                        reasons.append("box_exceeds_image")
            except ValueError:
                reasons.append("nonnumeric")
            if reasons:
                problems.append(
                    {
                        "label": label.relative_to(root).as_posix(),
                        "line": line_number,
                        "reasons": reasons,
                        "raw": line,
                    }
                )
    return {
        "row_formats": dict(formats),
        "class_annotation_counts": dict(classes),
        "problem_rows": problems,
        "problem_reason_counts": dict(Counter(r for p in problems for r in p["reasons"])),
    }


def inspect_source(archive, raw_root):
    before = sha256(archive)
    with ZipFile(archive) as z:
        config = yaml.safe_load(z.read("data.yaml"))
        readme = (
            z.read("README.roboflow.txt").decode("utf-8")
            if "README.roboflow.txt" in z.namelist()
            else "unknown"
        )
    metadata = config.get("roboflow", {})
    project = metadata.get("project", "unknown")
    if project not in PROJECTS:
        raise ValueError(f"Unrecognized project {project}; inspect identity before extraction")
    folder, upstream = PROJECTS[project]
    root = raw_root / folder
    extraction = safe_extract(archive, root)
    names = config["names"]
    names = (
        dict(enumerate(names)) if isinstance(names, list) else {int(k): v for k, v in names.items()}
    )
    source = f"{metadata.get('workspace', 'unknown')}/{project}"
    rows, hashes, label_problems = [], [], []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in IMAGE_SUFFIXES or not path.is_file():
            continue
        relative = path.relative_to(root)
        original_split = (
            relative.parts[0]
            if relative.parts[0] in {"train", "valid", "val", "test"}
            else "unknown"
        )
        label = root / original_split / "labels" / path.with_suffix(".txt").name
        problems, annotation_count = label_errors(label, set(names))
        label_problems.extend(problems)
        ids = set()
        if label.is_file():
            for line in label.read_text().splitlines():
                if line.strip() and line.split()[0].isdigit():
                    ids.add(int(line.split()[0]))
        classes = sorted(names[i] for i in ids if i in names)
        known_elephants = {"Elephant", "Asian Elephant", "African Elephant"}
        ambiguous = bool(ids - names.keys()) or any(name not in known_elephants for name in classes)
        species = "unknown"
        if label.is_file() and not ambiguous:
            if not classes:
                species = "none"
            elif set(classes) == {"Asian Elephant"}:
                species = "asian_elephant"
            elif set(classes) == {"African Elephant"}:
                species = "african_elephant"
            elif set(classes) == {"Asian Elephant", "African Elephant"}:
                species = "mixed"
        row = dict.fromkeys(FIELDS + EXTRAS, "unknown")
        digest = sha256(path)
        pixel_digest, variants = image_details(path)
        base, sequence = filename_candidates(path.name)
        row.update(
            id=hashlib.sha256(f"{source}/{relative.as_posix()}".encode()).hexdigest()[:24],
            file_name=relative.as_posix(),
            source=source,
            source_url=metadata.get("url", "unknown"),
            upstream_source_url=upstream,
            license=metadata.get("license", "unknown"),
            species=species,
            original_class=";".join(classes) if classes else "unknown",
            original_class_ids=";".join(str(i) for i in sorted(ids)) if ids else "unknown",
            target_class="elephant" if classes and not ambiguous else "unknown",
            contains_elephant="unknown"
            if ambiguous or not label.is_file()
            else ("true" if classes else "false"),
            original_split=original_split,
            final_split="unknown",
            split="unknown",
            source_root=f"data/raw/roboflow/{folder}",
            source_version=str(metadata.get("version", "unknown")),
            annotation_count=str(annotation_count),
            annotation_status="pending",
            label_validation="invalid" if problems else "valid",
            sha256=digest,
            pixel_sha256=pixel_digest,
            filename_sequence_candidate=sequence,
            filename_original_candidate=base,
            metadata_basis="exported class labels; conditions/location not verified",
            zip_file=archive.name,
        )
        rows.append(row)
        hashes.append((row, variants))
    if sha256(archive) != before:
        raise ValueError(f"Original ZIP changed: {archive}")
    metadata_report = {
        "folder": folder,
        "source": source,
        "zip_filename": archive.name,
        "zip_sha256": before,
        "source_url": metadata.get("url", "unknown"),
        "upstream_source_url": upstream,
        "license": metadata.get("license", "unknown"),
        "class_names": names,
        "export_format": "YOLOv11" if "YOLOv11" in readme else "unknown",
        "data_yaml_exists": True,
        "roboflow_metadata_exists": bool(metadata),
        "site_camera_event_metadata": "unknown",
        "day_night_metadata": "unknown",
        "infrared_thermal_metadata": "unknown",
        "readme": readme,
        "augmentation_export_statement": "No image augmentation techniques were applied."
        if "No image augmentation techniques were applied." in readme
        else "unknown",
        "extraction": extraction,
        "label_problem_count": len(label_problems),
        "label_problems": label_problems,
        "annotation_audit": annotation_audit(root, set(names)),
    }
    return rows, hashes, metadata_report


def duplicate_groups(rows, field):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row[field]].append(row)
    groups = []
    for digest, members in buckets.items():
        if len(members) > 1:
            groups.append(
                {
                    "hash": digest,
                    "ids": [r["id"] for r in members],
                    "sources": sorted({r["source"] for r in members}),
                    "original_splits": sorted({r["original_split"] for r in members}),
                }
            )
    return groups


def near_pairs(items):
    """Compare original hashes against each other's original/flip/central-crop hashes."""
    for index, (left, lv) in enumerate(items):
        for right, rv in items[index + 1 :]:
            if left["pixel_sha256"] == right["pixel_sha256"]:
                continue
            best = None
            for a, b, transform in [(lv[0], v, f"right-{i}") for i, v in enumerate(rv)] + [
                (v, rv[0], f"left-{i}") for i, v in enumerate(lv[1:], 1)
            ]:
                dh, ah = (a[0] ^ b[0]).bit_count(), (a[1] ^ b[1]).bit_count()
                if dh <= 6 and ah <= 6 and (best is None or dh + ah < best[0] + best[1]):
                    best = (dh, ah, transform)
            if best is not None:
                yield left, right, best


def source_summary(rows):
    base = summarize(rows)
    base.update(
        original_split_counts=dict(Counter(row["original_split"] for row in rows)),
        annotations=sum(int(row["annotation_count"]) for row in rows),
        zero_annotation_images=sum(row["annotation_count"] == "0" for row in rows),
        unknown_metadata_counts={
            field: sum(row[field] == "unknown" for row in rows)
            for field in (
                "species",
                "country",
                "site",
                "camera_id",
                "event_id",
                "time_of_day",
                "condition",
                "infrared",
                "thermal",
            )
        },
    )
    return base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incoming", type=Path, default=ML_DIR / "incoming")
    args = parser.parse_args()
    archives = sorted(args.incoming.rglob("*.zip"))
    if not archives:
        parser.error("No ZIPs found")
    all_rows, items, sources = [], [], []
    for archive in archives:
        print(f"Inspecting {archive.name}", flush=True)
        rows, hashes, report = inspect_source(archive, ML_DIR / "data/raw/roboflow")
        all_rows.extend(rows)
        items.extend(hashes)
        sources.append(report)
    manifest = ML_DIR / "data/manifests/dataset_manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS + EXTRAS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(all_rows)
    # Re-read CSV; inventory statistics are calculated from manifest records only.
    rows = read_manifest(manifest)
    write_json(ML_DIR / "results/dataset_summary.json", summarize(rows))
    for report in sources:
        source_rows = [r for r in rows if r["source"] == report["source"]]
        report["summary"] = source_summary(source_rows)
    write_json(ML_DIR / "results/source_inspection.json", {"sources": sources})
    exact = {field: duplicate_groups(rows, field) for field in ("sha256", "pixel_sha256")}
    write_json(ML_DIR / "results/duplicate_report.json", exact)
    candidates = defaultdict(list)
    sequences = defaultdict(list)
    for row in rows:
        candidates[(row["source"], row["filename_original_candidate"])].append(row)
        if row["filename_sequence_candidate"] != "unknown":
            sequences[(row["source"], row["filename_sequence_candidate"])].append(row)

    def family_report(buckets):
        return [
            {
                "source": key[0],
                "candidate": key[1],
                "ids": [r["id"] for r in members],
                "original_splits": sorted({r["original_split"] for r in members}),
            }
            for key, members in buckets.items()
            if len(members) > 1
        ]

    write_json(
        ML_DIR / "results/filename_leakage_report.json",
        {
            "note": "Filename evidence only; .rf. does not prove augmentation; sequence candidates require review.",
            "same_original_basename": family_report(candidates),
            "sequence_candidates": family_report(sequences),
        },
    )
    print("Comparing perceptual hashes (candidates, not confirmed duplicates)", flush=True)
    counts, cross_counts = Counter(), Counter()
    total, cross_source, cross_split = 0, 0, 0
    with (ML_DIR / "results/near_duplicate_pairs.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            (
                "left_id",
                "right_id",
                "dhash_distance",
                "ahash_distance",
                "transform",
                "cross_source",
                "cross_original_split",
            )
        )
        for left, right, best in near_pairs(items):
            different_source = left["source"] != right["source"]
            different_split = left["original_split"] != right["original_split"]
            total += 1
            cross_source += different_source
            cross_split += different_split
            for source in {left["source"], right["source"]}:
                counts[source] += 1
                cross_counts[source] += different_split
            writer.writerow((left["id"], right["id"], *best, different_source, different_split))
    write_json(
        ML_DIR / "results/near_duplicate_report.json",
        {
            "method": "64-bit dHash AND aHash distances <=6; original, horizontal flip, central 80% crop and flipped crop; exact pixel matches excluded",
            "limitations": "Candidate screen only: false positives/negatives possible, arbitrary crops not exhaustively covered. No automatic deletion.",
            "transform_legend": {
                "0": "original",
                "1": "horizontal flip",
                "2": "central crop",
                "3": "flipped central crop",
            },
            "pairs": total,
            "cross_source_pairs": cross_source,
            "cross_original_split_pairs": cross_split,
            "pairs_involving_source": dict(counts),
            "cross_split_pairs_involving_source": dict(cross_counts),
        },
    )
    print(
        f"Inspected {len(rows)} images; {total} near-duplicate candidate pairs. No files removed.",
        flush=True,
    )


if __name__ == "__main__":
    main()
