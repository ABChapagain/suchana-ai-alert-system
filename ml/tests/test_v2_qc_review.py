"""Contact-sheet generation must never certify visual review."""
import csv

from ml.scripts import qc_v2_dataset as qc


def test_generated_review_is_pending(tmp_path, monkeypatch):
    row = {
        'id': 'example', 'source': 'lila/wcs-camera-traps', 'split': 'test',
        'wcs_role': 'african_elephant', 'site': 'site', 'event_id': 'seq',
        'contains_elephant': 'true', 'annotation_count': '1',
    }
    monkeypatch.setattr(qc, 'QC_DIR', tmp_path)
    monkeypatch.setattr(qc, 'read_manifest', lambda _: [row])
    monkeypatch.setattr(qc, 'compute_hashes', lambda *args: [])
    monkeypatch.setattr(qc, 'generate_holdout_sheets', lambda _: None)
    qc.main()
    with (tmp_path / 'systematic_review.csv').open() as stream:
        reviewed = list(csv.DictReader(stream))
    assert reviewed[0]['visual_review_status'] == 'pending_human_review'
