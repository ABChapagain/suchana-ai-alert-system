"""Persistence and data boundaries use a disposable review tree."""
import hashlib
import json
import shutil

import pytest

from ml.tools.dataset_reviewer.app import ASIAN, ROOT, Store, yolo


@pytest.fixture
def store(tmp_path):
    for name in ['ml/data/manifests/v2_processed_manifest.csv',
                 'ml/results/v2_perceptual_match_review.csv',
                 'ml/results/v2_cross_split_hash_scan.json',
                 'ml/results/v2_qc/systematic_review.csv',
                 str(ASIAN / 'source_metadata.csv')]:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    return Store(tmp_path)


def test_catalog_and_preserved_decisions(store):
    assert {k: len(v) for k, v in store.items.items()} == {'pairs': 30, 'asian': 15, 'wcs': 1254}
    assert sum(p['established'] for p in store.items['pairs']) == 10
    assert sum(not p['established'] for p in store.items['pairs']) == 20
    for path in store.allowed:
        assert (ROOT / path).is_file()
    assert store.state == {}


def test_save_restart_and_protected_manifest(store):
    manifest = store.root / 'ml/data/manifests/v2_processed_manifest.csv'
    before = hashlib.sha256(manifest.read_bytes()).digest()
    original = store.root / 'ml/results/v2_perceptual_match_review.csv'
    original_bytes = original.read_bytes()
    store.save({'module': 'pairs', 'id': 'P01', 'decision': 'Unsure', 'notes': 'human correction'})
    again = Store(store.root)
    assert again.state['pairs:P01']['notes'] == 'human correction'
    assert again.items['pairs'][0]['established']
    assert original.read_bytes() == original_bytes
    assert hashlib.sha256(manifest.read_bytes()).digest() == before
    assert json.loads(json.dumps(again.export()))['human_decisions'] == again.state


def test_yolo_save_and_restore(store):
    item = store.items['asian'][0]
    store.save({'module': 'asian', 'id': item['id'], 'decision': 'Annotated', 'boxes': [[0.1, 0.2, 0.4, 0.6]], 'notes': ''})
    assert (store.root / item['label']).read_text() == '0 0.30000000 0.50000000 0.40000000 0.60000000\n'
    assert Store(store.root).state['asian:' + item['id']]['boxes'] == [[0.1, 0.2, 0.4, 0.6]]


@pytest.mark.parametrize('box', [[0, 0, 0, 1], [-0.1, 0, 0.2, 0.2], [0.9, 0, 0.2, 0.1], [0, 0, float('nan'), 1]])
def test_invalid_boxes(box):
    with pytest.raises(ValueError):
        yolo([box])


def test_no_implicit_annotation(store):
    with pytest.raises(ValueError):
        store.save({'module': 'asian', 'id': store.items['asian'][0]['id'], 'decision': 'Annotated', 'boxes': []})
    assert not store.file.exists()
