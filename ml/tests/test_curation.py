
import pytest

from ml.scripts.curate_dataset import Groups, assign_splits, curate_row
from ml.scripts.validate_dataset import label_errors


@pytest.mark.parametrize("line", ["0 0.1 0.2 0.8 0.2 0.8 0.9 0.1 0.2", "0 0.1 0.2 0.8 0.2 0.8 0.9"])
def test_polygon_extrema_conversion(line):
    text, action, *_ = curate_row(line, {0: "Elephant"}, (100, 100))
    assert action == "converted"
    assert list(map(float, text.split()[1:])) == pytest.approx([0.45, 0.55, 0.7, 0.7])


@pytest.mark.parametrize("name", ["Elephant", "Asian Elephant", "African Elephant"])
def test_mapping_preserves_geometry(name):
    text, action, *_ = curate_row("1 0.5 0.5 0.2 0.4", {1: name}, (100, 100))
    assert text.split()[0] == "0"
    assert list(map(float, text.split()[1:])) == pytest.approx([0.5, 0.5, 0.2, 0.4])
    assert action == "valid"


@pytest.mark.parametrize(
    "line",
    [
        "0 0.1 0.1 0.2 0.2 0.3 0.3",
        "0 0.1 0.2 0.1 0.2 0.1 0.2",
        "0 nan 0.5 0.2 0.2",
        "0 0.5 0.5 0 0.1",
        "0 0.9 0.5 0.4 0.1",
        "0 0.1 0.2 1.1 0.2 0.8 0.9",
    ],
)
def test_invalid_geometry_quarantined(line):
    with pytest.raises(ValueError):
        curate_row(line, {0: "Elephant"}, (100, 100))


def test_tiny_boundary_correction_and_output_validates(tmp_path):
    text, action, notes, excess, pixels = curate_row(
        "0 0.50002 0.5 1 0.5", {0: "Elephant"}, (640, 480)
    )
    assert action == "corrected"
    assert excess == pytest.approx(0.00002)
    assert pixels < 0.1
    label = tmp_path / "label.txt"
    label.write_text(text)
    assert label_errors(label)[0] == []


def test_normalized_and_pixel_tolerances_both_required():
    with pytest.raises(ValueError, match="exceeds tolerance"):
        curate_row("0 0.50009 0.5 1 0.5", {0: "Elephant"}, (4000, 4000))


def test_unknown_class_never_guessed():
    with pytest.raises(ValueError, match="ambiguous"):
        curate_row("0 0.5 0.5 0.2 0.2", {0: "0"}, (100, 100))


def test_full_frame_rounding_does_not_fail_strict_validator(tmp_path):
    text, *_ = curate_row("0 0.5 0.5 1 1", {0: "Elephant"}, (100, 100))
    label = tmp_path / "label.txt"
    label.write_text(text)
    assert label_errors(label) == ([], 1)


def test_related_graph_keeps_transitive_links():
    graph = Groups(["a", "b", "c", "d"])
    graph.join("a", "b")
    graph.join("b", "c")
    assert graph.root("a") == graph.root("c")
    assert graph.root("a") != graph.root("d")


def test_grouped_split_is_deterministic_and_keeps_strata():
    records = {
        str(i): dict(
            source="source",
            source_root="raw/night" if i < 4 else "raw/source",
            species="asian_elephant" if i % 2 else "african_elephant",
        )
        for i in range(30)
    }
    members = {f"g{i}": [str(i)] for i in range(30)}
    a = assign_splits(members, records)
    b = assign_splits(dict(reversed(list(members.items()))), records)
    assert a == b
    assert set(a.values()) == {"train", "val"}
    val = [records[members[g][0]] for g in a if a[g] == "val"]
    assert {r["species"] for r in val} == {"asian_elephant", "african_elephant"}
    assert any(r["source_root"] == "raw/night" for r in val)
