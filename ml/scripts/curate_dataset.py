"""Deterministic derived-only curation. No model inference or training."""

import csv
import hashlib
import json
import math
import random
import re
import shutil
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import yaml
from PIL import Image, ImageOps, ImageStat

if __package__:
    from .inspect_roboflow import sha256, write_json
    from .manifest import DEFAULT_MANIFEST, ML_DIR, read_manifest
else:
    from inspect_roboflow import sha256, write_json
    from manifest import DEFAULT_MANIFEST, ML_DIR, read_manifest

SEED = 42
TOLERANCE = 0.0001
PIXEL_TOLERANCE = 0.1
VERSION = "elephant_v1"


def curate_row(line, class_names, size):
    """Return normalized detection row, action and evidence; reject ambiguity."""
    parts = line.split()
    if not parts or not parts[0].isdigit() or int(parts[0]) not in class_names:
        raise ValueError("unknown class ID")
    if class_names[int(parts[0])] not in {"Elephant", "Asian Elephant", "African Elephant"}:
        raise ValueError("ambiguous target class")
    values = list(map(float, parts[1:]))
    if not all(math.isfinite(x) for x in values):
        raise ValueError("nonfinite coordinates")
    action, notes = "valid", "source class mapped to 0 elephant"
    if len(values) == 4:
        x, y, w, h = values
        if w <= 0 or h <= 0 or not all(0 <= v <= 1 for v in values):
            raise ValueError("invalid box dimensions/coordinates")
        left, top, right, bottom = x - w / 2, y - h / 2, x + w / 2, y + h / 2
    elif len(values) >= 6 and len(values) % 2 == 0:
        if not all(0 <= v <= 1 for v in values):
            raise ValueError("polygon vertex outside normalized image")
        points = list(zip(values[::2], values[1::2], strict=True))
        if points[-1] == points[0]:
            points.pop()
        area = (
            abs(
                sum(
                    a[0] * b[1] - b[0] * a[1]
                    for a, b in zip(points, points[1:] + points[:1], strict=True)
                )
            )
            / 2
        )
        if len(set(points)) < 3 or area <= 1e-12:
            raise ValueError("degenerate polygon")
        left, right = min(values[::2]), max(values[::2])
        top, bottom = min(values[1::2]), max(values[1::2])
        action, notes = (
            "converted",
            "YOLO segmentation instance polygon -> tight axis-aligned extrema box; visible extent only",
        )
    else:
        raise ValueError("unsupported annotation row format")
    excess = max(0, -left, -top, right - 1, bottom - 1)
    excess_pixels = max(
        0, -left * size[0], -top * size[1], (right - 1) * size[0], (bottom - 1) * size[1]
    )
    if excess:
        if excess > TOLERANCE or excess_pixels > PIXEL_TOLERANCE:
            raise ValueError(
                f"box overrun {excess:.12g} normalized / {excess_pixels:.12g} pixels exceeds tolerance"
            )
        action, notes = (
            "corrected",
            f"tiny numerical boundary error: {excess:.12g} normalized, {excess_pixels:.12g} pixels; clamp edges only",
        )
        left, top, right, bottom = max(0, left), max(0, top), min(1, right), min(1, bottom)
    # Round endpoints first; 12-decimal output retains subpixel precision. Float midpoint
    # roundoff at 1 is avoided by a 1e-12 inward margin when a box touches an edge.
    if left == 0:
        left = 1e-12
    if top == 0:
        top = 1e-12
    if right == 1:
        right = 1 - 1e-12
    if bottom == 1:
        bottom = 1 - 1e-12
    box = ((left + right) / 2, (top + bottom) / 2, right - left, bottom - top)
    return "0 " + " ".join(format(v, ".15g") for v in box), action, notes, excess, excess_pixels


class Groups:
    def __init__(self, ids):
        self.parent = {i: i for i in ids}

    def root(self, item):
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, a, b):
        a, b = self.root(a), self.root(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def assign_splits(members, records, seed=SEED):
    """Fixed-seed group selection minimizes validation size/stratum deviation."""

    def counts(ids):
        c = Counter(total=len(ids))
        for i in ids:
            row = records[i]
            c["source:" + row["source"]] += 1
            if row["species"] in {"asian_elephant", "african_elephant"}:
                c[row["species"]] += 1
            if row["source_root"].endswith("/night"):
                c["night_source"] += 1
        return c

    totals = counts([i for ids in members.values() for i in ids])
    target = {k: v * 0.15 for k, v in totals.items()}

    def score(c):
        return sum(((c[k] - v) / max(v, 1)) ** 2 for k, v in target.items())

    selected = set()
    current = Counter()
    keys = sorted(members)
    random.Random(seed).shuffle(keys)
    group_counts = {g: counts(ids) for g, ids in members.items()}
    # Greedy additions, then swaps of one group's side until no improvement.
    while True:
        best = None
        best_score = score(current)
        for g in keys:
            candidate = current.copy()
            candidate.subtract(group_counts[g]) if g in selected else candidate.update(
                group_counts[g]
            )
            if score(candidate) < best_score - 1e-12:
                best = (g, candidate)
                best_score = score(candidate)
        if best is None:
            break
        g, current = best
        if g in selected:
            selected.remove(g)
        else:
            selected.add(g)
    return {g: "val" if g in selected else "train" for g in keys}


def main():
    rows = read_manifest(DEFAULT_MANIFEST)
    records = {r["id"]: r for r in rows}
    output = ML_DIR / "data/processed" / VERSION
    if output.exists():
        raise SystemExit(
            "Processed release exists; never overwrite a frozen release. Use a new version or explicitly reviewed rebuild."
        )
    actions, review, labels, quarantine = defaultdict(Counter), [], {}, []
    for row in rows:
        root = ML_DIR / row["source_root"]
        image = root / row["file_name"]
        with Image.open(image) as im:
            size = im.size
        config = yaml.safe_load((root / "data.yaml").read_text())
        names = dict(enumerate(config["names"]))
        label = (
            root
            / row["original_split"]
            / "labels"
            / Path(row["file_name"]).with_suffix(".txt").name
        )
        converted = []
        bad = False
        for number, line in enumerate(label.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                text, action, notes, excess, pixels = curate_row(line, names, size)
                converted.append(text)
            except ValueError as exc:
                action, notes, excess, pixels = "quarantined", str(exc), "unknown", "unknown"
                bad = True
            actions[row["source"]][action] += 1
            if action != "valid":
                review.append(
                    dict(
                        source=row["source"],
                        image=row["file_name"],
                        image_id=row["id"],
                        line=number,
                        annotation_problem="polygon"
                        if len(line.split()) > 5
                        else "box_out_of_bounds",
                        original_annotation=line,
                        severity="low"
                        if action == "corrected"
                        else "format"
                        if action == "converted"
                        else "high",
                        recommended_action=action,
                        final_action=action,
                        notes=notes,
                        normalized_excess=excess,
                        pixel_excess=pixels,
                    )
                )
        if bad:
            quarantine.append(row)
        else:
            labels[row["id"]] = "\n".join(converted) + ("\n" if converted else "")
    for source in actions:
        for key in ("valid", "corrected", "converted", "quarantined", "unresolved"):
            actions[source].setdefault(key, 0)
    write_csv(ML_DIR / "results/annotation_review.csv", review)
    write_json(
        ML_DIR / "results/annotation_curation_summary.json",
        dict(
            unit="annotation rows; quarantine removes whole image",
            normalized_tolerance=TOLERANCE,
            pixel_tolerance=PIXEL_TOLERANCE,
            per_source=dict(actions),
            quarantined_images=Counter(r["source"] for r in quarantine),
        ),
    )
    # Related-image graph is built over ALL records, including excluded images, so a
    # quarantined bridge never allows remaining derivatives to cross splits.
    graph = Groups(records)
    edges = []

    def join(a, b, reason, confidence, status):
        graph.join(a, b)
        edges.append(
            dict(left_id=a, right_id=b, reason=reason, confidence=confidence, review_status=status)
        )

    reviewed = json.loads((ML_DIR / "results/near_duplicate_review_sample.json").read_text())
    for p in reviewed["pairs"]:
        join(
            p["left_id"], p["right_id"], "confirmed_cross_source_photo", "high", "visually_reviewed"
        )
    families = defaultdict(list)
    for row in rows:
        candidate = row["filename_sequence_candidate"]
        if candidate != "unknown":
            families[(row["source"], candidate)].append(row["id"])
        if row["source_root"].endswith("/elephant_main") and re.fullmatch(
            r"frame\d+_jpg", row["filename_original_candidate"]
        ):
            families[(row["source"], "frame4338_to5791_broadcast_sequence")].append(row["id"])
        # Sampled polygon frames and other ImageN frames form a conservative broadcast
        # collection; keep together without assigning a fictional camera/event ID.
        if row["source_root"].endswith("/elephant_main") and re.fullmatch(
            r"Image\d+_jpg", row["filename_original_candidate"]
        ):
            families[(row["source"], "ImageN_broadcast_collection")].append(row["id"])
    for (_, name), ids in families.items():
        for i in ids[1:]:
            join(
                ids[0],
                i,
                "filename_sequence:" + name,
                "high" if name.startswith(("yt-", "2564", "frame4338")) else "conservative",
                "filename_and_sample_review",
            )

    @lru_cache(maxsize=4000)
    def pixels(i, flip=False):
        row = records[i]
        with Image.open(ML_DIR / row["source_root"] / row["file_name"]) as im:
            rgb = im.convert("RGB")
            ratio = rgb.width / rgb.height
            if flip:
                rgb = ImageOps.mirror(rgb)
            thumb = rgb.resize((64, 64), Image.Resampling.LANCZOS)
            contrast = sum(ImageStat.Stat(thumb).stddev) / 3
            return thumb.tobytes(), ratio, contrast

    uncertain = []
    with (ML_DIR / "results/near_duplicate_pairs.csv").open() as stream:
        for p in csv.DictReader(stream):
            accepted = False
            if (
                int(p["dhash_distance"]) <= 6
                and int(p["ahash_distance"]) <= 6
                and p["transform"] in {"right-0", "right-1", "left-1"}
            ):
                a, ra, ca = pixels(p["left_id"])
                b, rb, cb = pixels(p["right_id"], p["transform"] != "right-0")
                mae = sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)
                if abs(ra / rb - 1) <= 0.02 and min(ca, cb) >= 10 and mae <= 12:
                    join(
                        p["left_id"],
                        p["right_id"],
                        f"strict_hash_and_rgb_mae:{mae:.4f}",
                        "high",
                        "automated_strict_screen",
                    )
                    accepted = True
            if not accepted:
                uncertain.append(p)
    all_members = defaultdict(list)
    for i in sorted(records):
        all_members[graph.root(i)].append(i)
    group_ids = {
        root: "g-" + hashlib.sha256("|".join(ids).encode()).hexdigest()[:16]
        for root, ids in all_members.items()
    }
    reasons = defaultdict(set)
    statuses = defaultdict(set)
    for e in edges:
        g = graph.root(e["left_id"])
        reasons[g].add(e["reason"].split(":")[0])
        statuses[g].add(e["review_status"])
    group_rows = []
    for row in rows:
        root = graph.root(row["id"])
        group_rows.append(
            dict(
                image_id=row["id"],
                source=row["source"],
                group_id=group_ids[root],
                group_reason=";".join(sorted(reasons[root])) or "singleton_no_confirmed_relation",
                confidence="high_or_conservative" if reasons[root] else "unknown",
                review_status=";".join(sorted(statuses[root])) or "unconfirmed_singleton",
            )
        )
    members = {
        group_ids[root]: [i for i in ids if i in labels] for root, ids in all_members.items()
    }
    members = {g: ids for g, ids in members.items() if ids}
    splits = assign_splits(members, records)
    final = []
    for row in rows:
        if row["id"] not in labels:
            continue
        group = group_ids[graph.root(row["id"])]
        split = splits[group]
        name = row["id"] + Path(row["file_name"]).suffix.lower()
        image_rel = f"images/{split}/{name}"
        label_rel = f"labels/{split}/{row['id']}.txt"
        (output / image_rel).parent.mkdir(parents=True, exist_ok=True)
        (output / label_rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ML_DIR / row["source_root"] / row["file_name"], output / image_rel)
        (output / label_rel).write_text(labels[row["id"]])
        final.append(
            dict(
                row,
                raw_file_name=row["file_name"],
                raw_source_root=row["source_root"],
                file_name=image_rel,
                source_root="data/processed/" + VERSION,
                split=split,
                final_split=split,
                group_id=group,
                annotation_status="curated",
                label_validation="valid",
                annotation_review_scope="deterministic geometry/class curation; not exhaustive semantic relabelling",
                dataset_version=VERSION,
            )
        )
    manifests = ML_DIR / "data/manifests"
    write_csv(manifests / "image_groups.csv", group_rows)
    write_csv(ML_DIR / "results/group_edges.csv", edges)
    write_csv(ML_DIR / "results/uncertain_near_duplicate_pairs.csv", uncertain)
    write_csv(manifests / "processed_manifest.csv", final)
    for split in ("train", "val"):
        write_csv(
            manifests / f"{split}_manifest.csv",
            [r for r in final if r["split"] == split],
            list(final[0]),
        )
    (output / "data.yaml").write_text(
        yaml.safe_dump(
            dict(
                path=str(output.resolve()),
                train="images/train",
                val="images/val",
                names={0: "elephant"},
            ),
            sort_keys=False,
        )
    )
    cross_groups = [
        group_ids[g]
        for g, ids in all_members.items()
        if len({records[i]["source"] for i in ids}) > 1
    ]
    confirmed_groups = {group_ids[graph.root(p["left_id"])] for p in reviewed["pairs"]}
    uncertain_cross = sum(
        splits.get(group_ids[graph.root(p["left_id"])])
        != splits.get(group_ids[graph.root(p["right_id"])])
        for p in uncertain
        if p["left_id"] in labels and p["right_id"] in labels
    )
    summary = dict(
        dataset_version=VERSION,
        seed=SEED,
        target_validation_fraction=0.15,
        image_groups=len(all_members),
        non_singleton_groups=sum(len(v) > 1 for v in all_members.values()),
        largest_group=max(map(len, all_members.values())),
        cross_source_related_groups=len(cross_groups),
        visually_confirmed_cross_source_groups=len(confirmed_groups),
        cross_split_groups=0,
        uncertain_pairs=len(uncertain),
        uncertain_pairs_crossing_split=uncertain_cross,
        source_counts={
            s: {
                "train": sum(r["source"] == s and r["split"] == "train" for r in final),
                "val": sum(r["source"] == s and r["split"] == "val" for r in final),
                "quarantined": sum(r["source"] == s for r in quarantine),
            }
            for s in sorted({r["source"] for r in rows})
        },
        species_counts={
            split: dict(Counter(r["species"] for r in final if r["split"] == split))
            for split in ("train", "val")
        },
        night_source_counts=dict(
            Counter(r["split"] for r in final if r["raw_source_root"].endswith("/night"))
        ),
        manifest_sha256={
            name: sha256(manifests / name)
            for name in (
                "train_manifest.csv",
                "val_manifest.csv",
                "processed_manifest.csv",
                "image_groups.csv",
            )
        },
        raw_manifest_sha256=sha256(DEFAULT_MANIFEST),
        grouping_rules="confirmed photo links; filename sequences; dHash<=6, aHash<=6 plus RGB MAE<=12/255 and aspect ratio within 2%; no low-confidence union",
        limitations="No Roboflow site/camera independence claim. Unknown/uncertain relations may remain across internal validation. Night source membership is not per-image verified night metadata.",
    )
    # Derive the boundary check rather than asserting it.
    assigned = defaultdict(set)
    for r in final:
        assigned[r["group_id"]].add(r["split"])
    summary["cross_split_groups"] = sum(len(v) > 1 for v in assigned.values())
    write_json(ML_DIR / "results/curation_split_summary.json", summary)
    write_json(output / "release.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
