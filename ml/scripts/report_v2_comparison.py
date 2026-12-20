"""Create tables, charts and deterministic failure examples from completed evaluation."""
import csv
import json

from PIL import Image, ImageDraw

from ml.scripts.evaluate_baseline import evaluate_predictions, load_ground_truth
from ml.scripts.manifest import ML_DIR, read_manifest


def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out = ML_DIR / 'results/comparison_v2'
    overall_rows, subgroup_rows, failures = [], [], []
    for benchmark in ['historical', 'fresh']:
        report = json.loads((out / benchmark / 'comparison.json').read_text())
        manifest = ML_DIR / ('data/manifests/test_manifest.csv' if benchmark == 'historical' else 'data/manifests/v2_r1_test_manifest.csv')
        root = ML_DIR / ('data/processed/elephant_v1' if benchmark == 'historical' else 'data/processed/elephant_v2_r1')
        rows = read_manifest(manifest)
        gt = load_ground_truth(root, rows)
        for model, entry in report['models'].items():
            for operating in ['fixed_0_35', 'validation_selected']:
                result = entry[operating]
                overall_rows.append(dict(benchmark=benchmark, model=model, operating=operating, **result['overall'], sequence_recall=result['sequence_level_recall']['recall'], positive_sequences=result['sequence_level_recall']['positive_sequences'], detected_sequences=result['sequence_level_recall']['detected']))
                for subgroup, r in result['subgroups'].items():
                    subgroup_rows.append(dict(benchmark=benchmark, model=model, operating=operating, subgroup=subgroup, sample_images=r['sample_images'], **(r['metrics'] or {})))
            predictions = json.loads((out / benchmark / f'{model}_predictions.json').read_text())['test']
            threshold = entry['selected_threshold']
            per_image = [(r, evaluate_predictions(gt, predictions, [r['id']], threshold)) for r in rows]
            for kind in ['fp', 'fn']:
                candidates = sorted([(r, m) for r, m in per_image if m[kind] > 0], key=lambda x: (-x[1][kind], x[0]['id']))[:2]
                for index, (r, m) in enumerate(candidates, 1):
                    image = Image.open(root / r['file_name']).convert('RGB')
                    draw = ImageDraw.Draw(image)
                    for box in gt[r['id']]:
                        draw.rectangle(box, outline='lime', width=4)
                    for pred in predictions.get(r['id'], []):
                        if pred['conf'] >= threshold:
                            draw.rectangle(pred['xyxy'], outline='red', width=4)
                    image.thumbnail((1200, 900))
                    path = out / 'failure_examples' / f'{benchmark}_{model}_{kind}_{index}_{r["id"]}.jpg'
                    path.parent.mkdir(exist_ok=True)
                    image.save(path, quality=88)
                    failures.append(dict(benchmark=benchmark, model=model, selection=kind, image_id=r['id'], role=r['wcs_role'], threshold=threshold, tp=m['tp'], fp=m['fp'], fn=m['fn'], artifact=str(path.relative_to(ML_DIR))))
            # Export low-confidence AP prediction stream as CSV, not operationally filtered.
            with (out / benchmark / f'{model}_predictions.csv').open('w', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['image_id', 'confidence', 'x1', 'y1', 'x2', 'y2'])
                for identifier, preds in predictions.items():
                    for p in preds:
                        writer.writerow([identifier, p['conf'], *p['xyxy']])
        fig, axes = plt.subplots(1, 3, figsize=(13, 4))
        for ax, metric, title in zip(axes, ['f1', 'map50', 'negative_fpr'], ['F1', 'mAP50 (ranked AP)', 'Negative-image FPR'], strict=True):
            for offset, operating in [(-0.18, 'fixed_0_35'), (0.18, 'validation_selected')]:
                rr = [r for r in overall_rows if r['benchmark'] == benchmark and r['operating'] == operating]
                ax.bar([i + offset for i in range(3)], [r[metric] for r in rr], width=0.36, label=operating)
            ax.set_xticks(range(3), ['COCO', 'v1', 'v2'])
            ax.set_ylim(0, 1)
            ax.set_title(title)
        axes[0].legend(fontsize=7)
        fig.suptitle(benchmark + ' benchmark; lower FPR is better')
        fig.tight_layout()
        fig.savefig(out / f'{benchmark}_comparison.png', dpi=180)
        plt.close(fig)
    for name, records in [('overall_metrics', overall_rows), ('subgroup_metrics', subgroup_rows), ('failure_examples', failures)]:
        (out / f'{name}.json').write_text(json.dumps(records, indent=2) + '\n')
        with (out / f'{name}.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    lines = ['# Suchana three-model measured comparison', '', 'Historical benchmark is development-informed for v2; fresh holdout is the primary external comparison.', '', 'All runs use identical images/labels within benchmark, imgsz640, NMS IoU0.70, matching IoU0.50, max_det300 and confidence floor0.001. AP uses all confidence-ranked predictions, not the operating threshold. Thresholds maximize F1 on common frozen697-image validation using grid0.10–0.50 in0.05 steps; ties retain the first/lower threshold. No test-based threshold selection.', '']
    for benchmark in ['fresh', 'historical']:
        lines += ['## ' + benchmark, '', '|Model|Operating|Conf|P|R|F1|AP50|AP50–95|TP|FP|FN|Negative FPR|Sequence recall|', '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for r in overall_rows:
            if r['benchmark'] == benchmark:
                lines.append('|'+ '|'.join(str(r[k]) for k in ['model','operating','conf_threshold','precision','recall','f1','map50','map50_95','tp','fp','fn','negative_fpr','sequence_recall'])+'|')
        lines += ['', '|Model|Operating|Subgroup|Images|GT boxes|TP|Recall|Negative FP images / negatives|FPR|', '|---|---|---|---:|---:|---:|---:|---|---:|']
        for r in subgroup_rows:
            if r['benchmark'] == benchmark:
                lines.append('|'+ '|'.join(str(r[k]) for k in ['model','operating','subgroup','sample_images','n_gt_boxes','tp','recall'])+'|'+f"{r['negative_fp_images']}/{r['n_negative_images']}|{r['negative_fpr']}|")
    lines += ['', '## Interpretation limits', '', 'Only8 Asian images/8 boxes across5 locations/sequences in fresh holdout; very limited evidence of Asian/Nepal generalization. WCS human visual review was44/1254, all original holdout positives, not representative. Four uncertain holdout examples retained; unreviewed labels rely on WCS. Common validation is development data. No Nepal camera-trap data, unknown Roboflow provenance/capture/IR conditions, no continuous-monitoring evaluation. Sequence recall describes sampled WCS bursts only. These still-image results do not establish false alarms/day, continuous event recall or end-to-end latency. Multiple data changes prevent attribution solely to hard negatives.', '', 'Failure examples use the two largest FP and FN counts per model/benchmark at validation-selected thresholds, ties by image ID. They are illustrative error cases, not a representative sample. Green=ground truth, red=prediction. See failure_examples.csv for exact IDs and counts.']
    lines += ['', '## Recommendation', '',
        'Recommend elephant_v2 at confidence 0.35 for the next academic prototype experiment, without integrating it yet. This threshold was selected on the common validation set, not either test set. Fresh holdout compared with COCO: F1 0.6538 vs 0.6058; AP50 0.6693 vs 0.5624; negative FPR 19/283 (6.71%) vs 34/283 (12.01%). V2 improves precision and slightly improves overall recall. It still misses 56/141 ground-truth boxes and produces false positives on 19 negative images. Empty-scene FPR worsens from 0/149 to 2/149. Thus this is a research recommendation, not safety certification.',
        'Fresh Asian recall is 4/8 vs COCO 2/8; African recall is identical at 81/133. Historical African recall is lower for v2 (62/142) than COCO (66/142), despite higher historical overall and Asian recall. V1 remains disadvantaged by large cattle/buffalo false-positive rates. Threshold0.50 for v1 is the predefined grid endpoint, not a claim of globally optimal threshold.',
        'Selecting a model after seeing this fresh comparison makes it model-selection evidence for future work; do not reuse it as an untouched independent test for later iterations.',
        '', '## Training evidence and reproducibility', '',
        'Returned archive:88 epochs, best epoch68. Best-epoch CSV precision0.81243 /recall0.74189 /AP50 0.808 /AP50–95 0.44988. Separate archived post-training validation precision0.8056811661 /recall0.7473950343 /AP50 0.8076559863 /AP50–95 0.4506475666. CSV elapsed time5246.39s; user-reported total5287.07s; validation JSON duration is null. These are distinct records and should not be conflated.',
        'Evaluation reran all models with identical single-image batches to bound memory; two initial full-list attempts were interrupted before reporting results. Historical rerun values differ slightly from older published runs; old outputs are preserved and this comparison uses only the new matched runs. Batch/preprocessing/runtime differences can affect inference; no claim of bitwise reproduction of old experiments. Test ground truth and initial/trained weight hashes were preserved. Common validation prediction streams and threshold sweeps match exactly between both benchmark runs.',
        'Torch and Ultralytics versions and weight/manifest checksums are recorded in each comparison.json. See preservation_verification.json, benchmark_composition.json, overall_metrics.csv, subgroup_metrics.csv and full low-confidence predictions. No retraining or test-threshold search was performed.']
    (out / 'COMPARISON.md').write_text('\n'.join(lines)+'\n')


if __name__ == '__main__':
    main()
