"""Verify subgroup denominators and AP independence from operating threshold."""
from ml.scripts.evaluate_three_models import summarize


def test_subgroup_denominators_and_sequence_recall():
    rows = [
        {'id': 'a', 'wcs_role': 'asian_elephant', 'contains_elephant': 'true', 'event_id': 'seq'},
        {'id': 'b', 'wcs_role': 'cattle', 'contains_elephant': 'false', 'event_id': 'neg'},
    ]
    gt = {'a': [(0, 0, 10, 10)], 'b': []}
    pred = {'a': [{'xyxy': (0, 0, 10, 10), 'conf': 0.4}], 'b': [{'xyxy': (0, 0, 10, 10), 'conf': 0.4}]}
    low, high = summarize(rows, gt, pred, 0.35), summarize(rows, gt, pred, 0.5)
    assert low['overall']['tp'] == low['overall']['fp'] == 1
    assert high['overall']['tp'] == high['overall']['fp'] == 0
    assert low['overall']['map50'] == high['overall']['map50']
    assert low['subgroups']['asian_elephant']['metrics']['n_gt_boxes'] == 1
    assert low['subgroups']['cattle']['metrics']['negative_fpr'] == 1
    assert low['sequence_level_recall']['recall'] == 1
    assert high['sequence_level_recall']['recall'] == 0


def test_bounded_inference_keeps_all_images(monkeypatch):
    from ml.scripts import evaluate_three_models as evaluation
    calls = []

    def infer(model, root, rows, cls, imgsz):
        calls.append((len(rows), cls, imgsz))
        return {r['id']: [] for r in rows}

    monkeypatch.setattr(evaluation, 'run_yolo_inference', infer)
    result = evaluation.bounded_inference(None, None, [{'id': 'a'}, {'id': 'b'}], 20, 640)
    assert result == {'a': [], 'b': []}
    assert calls == [(1, 20, 640), (1, 20, 640)]
