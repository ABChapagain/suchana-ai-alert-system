"""Explicit post-training three-model evaluation; shares established metric implementations."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from ml.scripts.evaluate_baseline import (
    evaluate_predictions,
    load_ground_truth,
    resolve_elephant_class_id,
    run_yolo_inference,
    select_threshold_on_val,
)
from ml.scripts.evaluate_custom import verify_custom_single_class
from ml.scripts.manifest import ML_DIR, read_manifest


def summarize(rows, gt, predictions, threshold):
    def metrics(ids):
        result = evaluate_predictions(gt, predictions, ids, threshold)
        result.pop('pr_curve_50', None)
        return result
    groups = {role: [r['id'] for r in rows if r.get('wcs_role') == role] for role in ('asian_elephant', 'african_elephant', 'cattle', 'buffalo', 'empty')}
    seq = defaultdict(list)
    for r in rows:
        if r['contains_elephant'] == 'true':
            seq[r['event_id']].append(r['id'])
    detected = sum(any(metrics([i])['tp'] > 0 for i in ids) for ids in seq.values())
    return {'overall': metrics([r['id'] for r in rows]), 'subgroups': {k: dict(sample_images=len(ids), metrics=metrics(ids) if ids else None) for k, ids in groups.items()}, 'sequence_level_recall': {'positive_sequences': len(seq), 'detected': detected, 'recall': detected / len(seq) if seq else None}}


def bounded_inference(model, root, rows, cls, imgsz):
    """Bound image-list materialization; identical single-image batches for all models."""
    predictions = {}
    for index, row in enumerate(rows):
        predictions.update(run_yolo_inference(model, root, [row], cls, imgsz))
        if (index + 1) % 100 == 0:
            print(f'  inferred {index + 1}/{len(rows)} images', flush=True)
    return predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--v2-weights', type=Path, required=True)
    parser.add_argument('--benchmark', choices=['historical', 'fresh'], required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    if args.out_dir.exists():
        raise ValueError('Refusing to overwrite prior evaluation')
    if not args.v2_weights.is_file():
        raise FileNotFoundError('V2 training must finish first')
    import torch
    import ultralytics
    from ultralytics import YOLO
    args.out_dir.mkdir(parents=True)
    val_root = ML_DIR / 'data/processed/elephant_v2_r1'
    val_path = ML_DIR / 'data/manifests/v2_r1_val_manifest.csv'
    test_path = ML_DIR / ('data/manifests/test_manifest.csv' if args.benchmark == 'historical' else 'data/manifests/v2_r1_test_manifest.csv')
    test_root = ML_DIR / ('data/processed/elephant_v1' if args.benchmark == 'historical' else 'data/processed/elephant_v2_r1')
    val, test = read_manifest(val_path), read_manifest(test_path)
    assert all(r['split'] == 'val' for r in val) and all(r['split'] == 'test' for r in test)
    assert not {r['id'] for r in val} & {r['id'] for r in test}
    gt_val, gt_test = load_ground_truth(val_root, val), load_ground_truth(test_root, test)
    report = {'torch_version': torch.__version__, 'ultralytics_version': ultralytics.__version__, 'benchmark': args.benchmark, 'historical_is_development_informed': True, 'common_validation_is_development_data': True, 'imgsz': 640, 'inference_batch': 1, 'nms_iou': 0.7, 'matching_iou': 0.5, 'threshold_rule': 'Existing F1-maximization grid on common v2_r1 validation only', 'test_manifest_sha256': hashlib.sha256(test_path.read_bytes()).hexdigest(), 'val_manifest_sha256': hashlib.sha256(val_path.read_bytes()).hexdigest(), 'models': {}}
    for name, weights in [('coco', ML_DIR.parent / 'detector/model/yolo11n.pt'), ('v1', ML_DIR / 'models/elephant_v1/weights/best.pt'), ('v2', args.v2_weights)]:
        print(f'Evaluating {name} on {args.benchmark}', flush=True)
        model = YOLO(str(weights))
        cls = resolve_elephant_class_id(model.names) if name == 'coco' else verify_custom_single_class(model.names)
        assert cls == (20 if name == 'coco' else 0)
        vp = bounded_inference(model, val_root, val, cls, 640)
        threshold, sweep = select_threshold_on_val(gt_val, vp, [r['id'] for r in val])
        predictions = bounded_inference(model, test_root, test, cls, 640)
        (args.out_dir / f'{name}_predictions.json').write_text(json.dumps({'validation': vp, 'test': predictions}) + '\n')
        report['models'][name] = {'weights_sha256': hashlib.sha256(weights.read_bytes()).hexdigest(), 'class_id': cls, 'selected_threshold': threshold, 'validation_sweep': sweep, 'fixed_0_35': summarize(test, gt_test, predictions, 0.35), 'validation_selected': summarize(test, gt_test, predictions, threshold)}
    (args.out_dir / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
