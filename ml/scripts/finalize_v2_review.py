"""Build additive elephant_v2_r1 from saved human decisions; originals stay immutable."""
import csv
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

from ml.scripts.qc_v2_dataset import compute_hashes, find_perceptual_matches
from ml.scripts.validate_dataset import validate
from ml.tools.dataset_reviewer.app import ROOT, Store, yolo


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    store = Store()
    manifests = ROOT / 'ml/data/manifests'
    results = ROOT / 'ml/results/v2_r1'
    target = ROOT / 'ml/data/processed/elephant_v2_r1'
    if target.exists() or results.exists():
        raise SystemExit('Revision already exists; refusing overwrite')
    rows = list(csv.DictReader((manifests / 'v2_processed_manifest.csv').open()))
    original = ROOT / 'ml/data/processed/elephant_v2'
    by_id = {r['id']: r for r in rows}
    excluded = {}
    pairs = []

    def exclude_group(identifier, reason):
        row = by_id[identifier]
        for r in rows:
            if r['split'] in ('train', 'val') and (r['id'] == identifier or r['group_id'] == row['group_id'] or (r['site'] != 'unknown' and r['site'] == row['site']) or (r['event_id'] != 'unknown' and r['event_id'] == row['event_id'])):
                excluded.setdefault(r['id'], []).append(reason)

    for p in store.items['pairs']:
        decision = store.state.get('pairs:' + p['id'])
        if not decision and not p['established']:
            raise ValueError('Missing human decision: ' + p['id'])
        decision = decision or {'decision': 'Different unrelated images', 'notes': 'Preserved inherited finding'}
        pairs.append(dict(p, human_review=decision))
        if decision['decision'] != 'Different unrelated images':
            # Prefer excluding train for train/val conflict; protect every test image.
            candidates = [by_id[i] for i in [p['id_a'], p['id_b']] if i in by_id and by_id[i]['split'] != 'test']
            if candidates:
                chosen = sorted(candidates, key=lambda r: (r['split'] != 'train', r['id']))[0]
                exclude_group(chosen['id'], p['id'] + ': ' + decision['decision'])
            else:
                raise ValueError('Protected-test-only conflict requires explicit revision')
    wcs_reviews = []
    for item in store.items['wcs']:
        review = store.state.get('wcs:' + item['id'])
        if review:
            wcs_reviews.append(dict(item, human_review=review))
            if review['decision'] != 'Correct' and item['split'] != 'test':
                exclude_group(item['id'], 'WCS review: ' + review['decision'])
            elif item['split'] == 'test' and review['decision'] in ('Incorrect bounding box', 'Missing elephant annotation', 'Elephant present in negative image'):
                excluded[item['id']] = ['Objective annotation defect: ' + review['notes']]
    # Ambiguous/unsure original test examples retained: no evidence to relabel or remove difficulty.
    retained = [dict(r) for r in rows if r['id'] not in excluded]
    asian_rows = []
    asian_rejected = []
    existing = rows + list(csv.DictReader((manifests / 'processed_manifest.csv').open()))
    for a in store.items['asian']:
        review = store.state.get('asian:' + a['id'])
        if not review:
            raise ValueError('Missing Asian review: ' + a['id'])
        if review['decision'] != 'Annotated':
            asian_rejected.append({'id': a['id'], 'reason': review['decision'], 'notes': review['notes']})
            continue
        source = ROOT / a['images'][0]
        assert digest(source) == a['sha256']
        assert (ROOT / a['label']).read_text() == yolo(review['boxes'])
        assert review['boxes']
        assert not any(r['sha256'] == a['sha256'] or r['pixel_sha256'] == a['pixel_sha256'] or r['site'] == 'wcs-loc-' + a['location'] or r['event_id'] == a['sequence_id'] for r in existing)
        r = {key: 'unknown' for key in rows[0]}
        r.update(id=a['id'], file_name=f"images/test/{a['id']}.jpg", source=a['source'], source_url=a['source_url'], license=a['license'], species='asian_elephant', country=a['country'], site='wcs-loc-' + a['location'], event_id=a['sequence_id'], contains_elephant='true', split='test', original_split=a['original_split'], final_split='test', original_class='elephas maximus', target_class='elephant', annotation_count=str(len(review['boxes'])), annotation_status='reviewed', label_validation='valid', sha256=a['sha256'], pixel_sha256=a['pixel_sha256'], group_id='wcs-loc-' + a['location'], annotation_review_scope='explicit human Annotated decision', datetime=a['datetime'], wcs_role='asian_elephant')
        asian_rows.append(r)
    results.mkdir(parents=True)
    target.mkdir(parents=True)
    for split in ('train', 'val', 'test'):
        for kind in ('images', 'labels'):
            (target / kind / split).mkdir(parents=True)
    for r in retained:
        shutil.copy2(original / r['file_name'], target / r['file_name'])
        label = Path(r['file_name'].replace('images/', 'labels/')).with_suffix('.txt')
        shutil.copy2(original / label, target / label)
    for r in asian_rows:
        a = next(a for a in store.items['asian'] if a['id'] == r['id'])
        shutil.copy2(ROOT / a['images'][0], target / r['file_name'])
        label_target = (target / r['file_name'].replace('images/', 'labels/')).with_suffix('.txt')
        # Preserve human geometry; round inward only at an exact image edge.
        lines = []
        for line in (ROOT / a['label']).read_text().splitlines():
            cls, cx, cy, w, h = map(float, line.split())
            w = min(w, 2 * cx, 2 * (1 - cx))
            h = min(h, 2 * cy, 2 * (1 - cy))
            lines.append(f'0 {cx:.10f} {cy:.10f} {w:.10f} {h:.10f}')
        label_target.write_text('\n'.join(lines) + '\n')
    final = retained + asian_rows
    for r in final:
        r['dataset_version'] = 'elephant_v2_r1'
        r['source_root'] = 'data/processed/elephant_v2_r1'
    (target / 'data.yaml').write_text('path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: elephant\n')
    for split in ('train', 'val', 'test', 'processed'):
        write_csv(manifests / f'v2_r1_{split}_manifest.csv', final if split == 'processed' else [r for r in final if r['split'] == split])
    errors = validate(target, manifests / 'v2_r1_processed_manifest.csv')
    assert not errors, errors
    # Full new cross-split scan and Asian-vs-historical scan. Known unrelated pairs are permitted.
    hashed = {s: compute_hashes(target, [r for r in final if r['split'] == s]) for s in ('train', 'val', 'test')}
    historical = list(csv.DictReader((manifests / 'test_manifest.csv').open()))
    hh = compute_hashes(ROOT / 'ml/data/processed/elephant_v1', historical)
    matches = []
    for a, b in [('train', 'val'), ('train', 'test'), ('val', 'test')]:
        matches += find_perceptual_matches(hashed[a], hashed[b], a + '_vs_' + b)
    for split in ('train', 'val'):
        matches += find_perceptual_matches(hashed[split], hh, split + '_vs_historical')
    matches += find_perceptual_matches(compute_hashes(target, asian_rows), hh, 'asian_vs_historical')
    known = {frozenset((p['id_a'], p['id_b'])) for p in pairs if p['human_review']['decision'] == 'Different unrelated images'}
    unresolved = [p for p in matches if frozenset((p['id_a'], p['id_b'])) not in known]
    checksums = {f'v2_r1_{s}_manifest.csv': digest(manifests / f'v2_r1_{s}_manifest.csv') for s in ('train', 'val', 'test', 'processed')}
    counts = {}
    for split in ('train', 'val', 'test'):
        rr = [r for r in final if r['split'] == split]
        counts[split] = {'images': len(rr), 'positive': sum(r['contains_elephant'] == 'true' for r in rr), 'negative': sum(r['contains_elephant'] == 'false' for r in rr), 'boxes': sum(int(r['annotation_count']) for r in rr), 'species': dict(Counter(r['species'] for r in rr)), 'roles': dict(Counter(r['wcs_role'] for r in rr)), 'sources': dict(Counter(r['source'] for r in rr)), 'known_locations': len({r['site'] for r in rr if r['site'] != 'unknown'}), 'known_sequences': len({r['event_id'] for r in rr if r['event_id'] != 'unknown'})}
    summary = {'revision': 'elephant_v2_r1', 'counts': counts, 'exclusions': excluded, 'asian_included': len(asian_rows), 'asian_boxes': sum(int(r['annotation_count']) for r in asian_rows), 'asian_locations': len({r['site'] for r in asian_rows}), 'asian_sequences': len({r['event_id'] for r in asian_rows}), 'asian_excluded': asian_rejected, 'pair_decisions': dict(Counter(p['human_review']['decision'] for p in pairs)), 'wcs_decisions': dict(Counter(r['human_review']['decision'] for r in wcs_reviews)), 'wcs_reviewed': len(wcs_reviews), 'wcs_unreviewed': len(store.items['wcs']) - len(wcs_reviews), 'wcs_coverage': dict(Counter(r['split'] + '/' + r['category'] for r in wcs_reviews)), 'manifest_sha256': checksums, 'validator_issues': errors, 'perceptual_candidates': matches, 'unresolved_candidates': unresolved, 'human_review_sha256': digest(store.file)}
    (results / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    (results / 'human_review_snapshot.json').write_text(json.dumps(store.state, indent=2) + '\n')
    (results / 'pair_actions.json').write_text(json.dumps(pairs, indent=2) + '\n')
    (results / 'wcs_review.json').write_text(json.dumps(wcs_reviews, indent=2) + '\n')
    print(json.dumps(summary, indent=2))
    assert not unresolved, 'New perceptual candidates require conservative resolution before freeze'


if __name__ == '__main__':
    main()
