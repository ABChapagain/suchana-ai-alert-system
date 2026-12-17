"""Investigate official WCS metadata only. Never downloads images."""

import csv
import hashlib
import json
import re
import sqlite3
from zipfile import ZipFile

import ijson

if __package__:
    from .manifest import ML_DIR
else:
    from manifest import ML_DIR

FOLDER = ML_DIR / "data/external/wcs_metadata"
ELEPHANTS = ("elephas maximus", "loxodonta africana")


def sanitized_metadata(archive):
    """Handle only the official metadata's bare datetime NaN, preserving original ZIP."""
    destination = archive.with_suffix("")
    total = 0
    tail = b""
    with ZipFile(archive) as z, z.open(z.namelist()[0]) as stream, destination.open("wb") as output:
        while chunk := stream.read(1024 * 1024):
            data, count = re.subn(
                rb'(?<!\\)"datetime"(\s*:\s*)NaN', rb'"datetime"\1null', tail + chunk
            )
            total += count
            output.write(data[:-128])
            tail = data[-128:]
        output.write(tail)
    return destination, total


def items(path, prefix):
    with path.open("rb") as stream:
        yield from ijson.items(stream, prefix + ".item", use_float=True)


def batches(iterable, size=5000):
    batch = []
    for row in iterable:
        batch.append(row)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


def main():
    db_path = FOLDER / "metadata.sqlite"
    archives = {
        "wcs_camera_traps": FOLDER / "wcs_camera_traps.json.zip",
        "wcs_20220205_bboxes_with_classes": FOLDER / "wcs_20220205_bboxes_with_classes.zip",
    }
    paths = {}
    nan = {}
    for stem, archive in archives.items():
        derived = FOLDER / (stem + ".json")
        if derived.exists():
            paths[stem] = derived
            nan_audit = ML_DIR / "results/wcs_metadata_nan_audit.json"
            nan[stem] = (
                json.loads(nan_audit.read_text()).get(derived.name) if nan_audit.exists() else None
            )
        else:
            paths[stem], nan[stem] = sanitized_metadata(archive)
    base = paths["wcs_camera_traps"]
    box = paths["wcs_20220205_bboxes_with_classes"]
    categories = {int(c["id"]): c["name"] for c in items(base, "categories")}
    box_categories = {int(c["id"]): c["name"] for c in items(box, "categories")}
    splits = json.loads((FOLDER / "wcs_splits.json").read_text())
    by_location = {
        str(loc): split for split in ("train", "val", "test") for loc in splits.get(split, [])
    }
    # Official file may spell validation differently; retain exact supplied keys.
    for split, locations in splits.items():
        if split != "dataset":
            for loc in locations:
                by_location[str(loc)] = split
    db = sqlite3.connect(db_path)
    existing_tables = {
        r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not {"images", "annotations", "boxes"}.issubset(existing_tables):
        db.executescript("""
        CREATE TABLE images(id TEXT PRIMARY KEY, file TEXT, seq TEXT, location TEXT, country TEXT, corrupt INT, split TEXT, width INT, height INT);
        CREATE TABLE annotations(image_id TEXT, category TEXT);
        CREATE TABLE boxes(image_id TEXT, category TEXT, sequence_level INT, valid_box INT);
        """)

        def images():
            for r in items(base, "images"):
                loc = str(r.get("location", "unknown"))
                yield (
                    r["id"],
                    r["file_name"],
                    r.get("seq_id", "unknown"),
                    loc,
                    r.get("country_code", "unknown"),
                    int(bool(r.get("corrupt", False))),
                    by_location.get(loc, "unknown"),
                    r.get("width"),
                    r.get("height"),
                )

        print("Indexing WCS image metadata", flush=True)
        for batch in batches(images()):
            db.executemany("INSERT INTO images VALUES (?,?,?,?,?,?,?,?,?)", batch)
        print("Indexing source class labels", flush=True)
        for batch in batches(
            (a["image_id"], categories.get(int(a["category_id"]), "unknown"))
            for a in items(base, "annotations")
        ):
            db.executemany("INSERT INTO annotations VALUES (?,?)", batch)
        print("Indexing bounding-box metadata", flush=True)

        def boxes():
            for a in items(box, "annotations"):
                b = a.get("bbox")
                valid = isinstance(b, list) and len(b) == 4 and b[2] > 0 and b[3] > 0 and min(b) >= 0
                yield (
                    a["image_id"],
                    box_categories.get(int(a["category_id"]), "unknown"),
                    int(bool(a.get("sequence_level_annotation", False))),
                    int(valid),
                )

        for batch in batches(boxes()):
            db.executemany("INSERT INTO boxes VALUES (?,?,?,?)", batch)
    db.executescript(
        "CREATE INDEX IF NOT EXISTS ann_image ON annotations(image_id);"
        "CREATE INDEX IF NOT EXISTS ann_cat ON annotations(category);"
        "CREATE INDEX IF NOT EXISTS ann_cat_img ON annotations(category, image_id);"
        "CREATE INDEX IF NOT EXISTS box_image ON boxes(image_id);"
        "CREATE INDEX IF NOT EXISTS box_cat ON boxes(category);"
        "CREATE INDEX IF NOT EXISTS box_img_cat ON boxes(image_id, category);"
    )
    db.commit()

    def scalar(sql, params=()):
        return db.execute(sql, params).fetchone()[0]

    def stats(sql, params=()):
        return dict(
            zip(
                ("images", "sequences", "locations"),
                db.execute(
                    "SELECT count(DISTINCT id),count(DISTINCT seq),count(DISTINCT location) FROM ("
                    + sql
                    + ")",
                    params,
                ).fetchone(),
                strict=True,
            )
        )

    report = {
        "official_page": "https://lila.science/datasets/wcscameratraps",
        "datetime_NaN_replaced_in_derived_copy": nan,
        "total_image_records": scalar("SELECT count(*) FROM images"),
        "category_names": categories,
        "elephants": {},
        "official_location_counts": {k: len(v) for k, v in splits.items() if k != "dataset"},
        "images_downloaded": 0,
    }
    accessible = "i.corrupt=0 AND i.file NOT LIKE 'humans/%'"
    for species in ELEPHANTS:
        query = "SELECT DISTINCT i.* FROM images i JOIN annotations a ON a.image_id=i.id WHERE a.category=?"
        boxed = (
            query
            + " AND EXISTS(SELECT 1 FROM boxes b WHERE b.image_id=i.id AND b.category=a.category AND b.valid_box=1 AND b.sequence_level=0)"
        )
        info = {
            "labelled": stats(query, (species,)),
            "accessible": stats(query + " AND " + accessible, (species,)),
            "with_species_boxes": stats(boxed + " AND " + accessible, (species,)),
            "by_official_split": {},
            "countries": dict(
                db.execute(
                    "SELECT country,count(*) FROM (" + query + ") GROUP BY country", (species,)
                )
            ),
        }
        for split in ("train", "val", "test", "unknown"):
            info["by_official_split"][split] = {
                "labelled": stats(query + " AND i.split=?", (species, split)),
                "boxed_accessible": stats(
                    boxed + " AND " + accessible + " AND i.split=?", (species, split)
                ),
            }
        info["locations"] = dict(
            db.execute(
                "SELECT location,count(*) FROM (" + query + ") GROUP BY location", (species,)
            )
        )
        report["elephants"][species] = info
    # Exclude any image with elephant or human class, missing/corrupt image and
    # withheld human file; multiple class annotations cannot leak positives here.
    negative = f"SELECT i.* FROM images i WHERE {accessible} AND NOT EXISTS(SELECT 1 FROM annotations a WHERE a.image_id=i.id AND a.category IN ('elephas maximus','loxodonta africana','human')) AND EXISTS(SELECT 1 FROM annotations a WHERE a.image_id=i.id)"
    empty = (
        negative
        + " AND EXISTS(SELECT 1 FROM annotations a WHERE a.image_id=i.id AND a.category='empty')"
    )
    report["negative_pool"] = {
        "all": stats(negative),
        "empty": stats(empty),
        "official_test": stats(negative + " AND i.split='test'"),
        "official_test_empty": stats(empty + " AND i.split='test'"),
    }
    report["confusable_test_categories"] = {
        c: stats(
            negative
            + " AND i.split='test' AND EXISTS(SELECT 1 FROM annotations a WHERE a.image_id=i.id AND a.category=?)",
            (c,),
        )
        for c in categories.values()
        if any(word in c for word in ("bos taurus", "bubalus", "syncerus", "rhinoceros"))
    }
    report["category_map_consistent"] = all(
        box_categories.get(k) == v for k, v in categories.items()
    )
    # Keep all elephant candidate metadata for a reproducible later sample, no image GET.
    candidate_query = (
        "SELECT DISTINCT i.id,i.file,i.seq,i.location,i.country,i.split,a.category,EXISTS(SELECT 1 FROM boxes b WHERE b.image_id=i.id AND b.category=a.category AND b.valid_box=1 AND b.sequence_level=0) FROM images i JOIN annotations a ON i.id=a.image_id WHERE a.category IN ('elephas maximus','loxodonta africana') AND "
        + accessible
        + " ORDER BY a.category,i.location,i.seq,i.id"
    )
    with (ML_DIR / "results/wcs_elephant_candidates.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            (
                "image_id",
                "file_name",
                "sequence_id",
                "location",
                "country_code",
                "official_split",
                "species",
                "has_species_box",
            )
        )
        writer.writerows(db.execute(candidate_query))
    report["metadata_sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in FOLDER.glob("*.zip")
    }
    (ML_DIR / "results/wcs_metadata_summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(
        json.dumps({k: v for k, v in report.items() if k not in ("category_names",)}, indent=2),
        flush=True,
    )
    db.close()


if __name__ == "__main__":
    main()
