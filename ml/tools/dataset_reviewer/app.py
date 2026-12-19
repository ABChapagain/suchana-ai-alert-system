"""Local-only dataset review server; no external resources or production imports."""
import csv
import json
import math
import secrets
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[3]
ASIAN = Path('ml/data/review/v2_asian_elephants')
DECISIONS = {
    'pairs': ['Same photograph or duplicate', 'Related frames or derivatives', 'Different unrelated images', 'Unsure'],
    'asian': ['Annotated', 'Ambiguous or unsuitable', 'Unsure'],
    'wcs': ['Correct', 'Missing elephant annotation', 'Incorrect bounding box', 'Elephant present in negative image', 'Ambiguous or unsuitable', 'Unsure'],
}


def read_csv(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def yolo(boxes):
    lines = []
    for box in boxes:
        if len(box) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in box):
            raise ValueError('Boxes require four finite numbers')
        x, y, w, h = box
        if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 and 0 < h <= 1 and x + w <= 1.0000001 and y + h <= 1.0000001):
            raise ValueError('Box lies outside image or has zero area')
        lines.append(f'0 {x + w / 2:.8f} {y + h / 2:.8f} {w:.8f} {h:.8f}')
    return '\n'.join(lines) + ('\n' if lines else '')


def load_boxes(path):
    if not path.exists():
        return []
    result = []
    for line in path.read_text().splitlines():
        if line.strip():
            cls, cx, cy, w, h = map(float, line.split())
            if cls != 0:
                raise ValueError('Only elephant class 0 is supported')
            result.append([cx - w / 2, cy - h / 2, w, h])
    return result


class Store:
    def __init__(self, root=ROOT):
        self.root = root
        self.file = root / 'ml/data/review/human_review/decisions.json'
        self.lock = threading.Lock()
        manifests = read_csv(root / 'ml/data/manifests/v2_processed_manifest.csv')
        by_id = {r['id']: r for r in manifests}
        pairs = read_csv(root / 'ml/results/v2_perceptual_match_review.csv')
        known = {frozenset((p['id_a'], p['id_b'])) for p in pairs}
        extra = json.loads((root / 'ml/results/v2_cross_split_hash_scan.json').read_text())['candidates']
        for p in extra:
            if frozenset((p['id_a'], p['id_b'])) in known:
                continue
            p = dict(p, pair_id=f'EX{len(pairs) - 26:02d}', decision='Pending')
            for suffix in ('a', 'b'):
                r = by_id[p['id_' + suffix]]
                p['image_path_' + suffix] = 'ml/data/processed/elephant_v2/' + r['file_name']
                p['location_' + suffix] = r['site']
                p['sequence_' + suffix] = r['event_id']
            p['protected_boundary'] = 'yes' if 'test' in (p['split_a'], p['split_b']) else 'no'
            pairs.append(p)
        for p in pairs:
            p['id'] = p['pair_id']
            p['images'] = [p['image_path_a'], p['image_path_b']]
            p['established'] = p['decision'] == 'Unrelated images'
        asian = read_csv(root / ASIAN / 'source_metadata.csv')
        for r in asian:
            r['id'] = r['image_id']
            r['images'] = [str(ASIAN / r['review_file'])]
            r['label'] = str(ASIAN / 'labels_pending' / Path(r['review_file']).with_suffix('.txt').name)
            r['boxes'] = load_boxes(root / r['label'])
        wcs = read_csv(root / 'ml/results/v2_qc/systematic_review.csv')
        for r in wcs:
            m = by_id[r['image_id']]
            r['id'] = r['image_id']
            r['images'] = ['ml/data/processed/elephant_v2/' + m['file_name']]
            r['boxes'] = load_boxes((root / r['images'][0].replace('/images/', '/labels/')).with_suffix('.txt'))
            role = r['wcs_role']
            r['category'] = ('Fresh holdout' if r['split'] == 'test' else 'Elephant positives' if r['contains_elephant'] == 'true' else {'cattle': 'Cattle negatives', 'buffalo': 'Buffalo negatives', 'empty': 'Empty scenes'}.get(role, 'Other wildlife negatives'))
        self.items = {'pairs': pairs, 'asian': asian, 'wcs': wcs}
        self.allowed = {image for items in self.items.values() for r in items for image in r['images']}
        self.state = json.loads(self.file.read_text()) if self.file.exists() else {}

    def save(self, payload):
        module, identifier = payload['module'], payload['id']
        if module not in self.items or payload['decision'] not in DECISIONS[module]:
            raise ValueError('Invalid module or decision')
        item = next((r for r in self.items[module] if r['id'] == identifier), None)
        if item is None:
            raise ValueError('Unknown item')
        notes = payload.get('notes', '')
        if not isinstance(notes, str) or len(notes) > 10000:
            raise ValueError('Invalid notes')
        record = {'decision': payload['decision'], 'notes': notes, 'reviewer': 'local human', 'saved_at': datetime.now(UTC).isoformat()}
        if module == 'asian':
            boxes = payload.get('boxes', [])
            label = yolo(boxes)
            if record['decision'] == 'Annotated' and not boxes:
                raise ValueError('Annotated requires at least one box; flag unsuitable/unsure otherwise')
            record['boxes'] = boxes
        with self.lock:
            if module == 'asian':
                target = self.root / item['label']
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() and not target.with_suffix('.txt.original').exists():
                    target.with_suffix('.txt.original').write_bytes(target.read_bytes())
                temp = target.with_suffix('.txt.tmp')
                temp.write_text(label)
                temp.replace(target)
            self.state[f'{module}:{identifier}'] = record
            self.file.parent.mkdir(parents=True, exist_ok=True)
            temp = self.file.with_suffix('.tmp')
            temp.write_text(json.dumps(self.state, indent=2) + '\n')
            temp.replace(self.file)

    def export(self):
        return {'human_decisions': self.state, 'items': self.items, 'note': 'Human decisions are proposals only; no official dataset changes applied.'}


def serve():
    store = Store()
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def respond(self, data, mime='application/json', status=200):
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def valid_host(self):
            return self.headers.get('Host') in ('127.0.0.1:8765', 'localhost:8765')

        def do_GET(self):
            if not self.valid_host():
                return self.respond(b'Invalid host', 'text/plain', 403)
            route = urlparse(self.path)
            if route.path == '/':
                return self.respond((Path(__file__).with_name('index.html')).read_bytes(), 'text/html; charset=utf-8')
            if route.path == '/api':
                return self.respond(json.dumps({'items': store.items, 'state': store.state, 'choices': DECISIONS, 'token': token}).encode())
            if route.path == '/export':
                return self.respond(json.dumps(store.export(), indent=2).encode())
            if route.path == '/image':
                path = parse_qs(route.query).get('path', [''])[0]
                if path in store.allowed:
                    return self.respond((store.root / path).read_bytes(), 'image/jpeg')
            self.respond(b'Not found', 'text/plain', 404)

        def do_POST(self):
            if not self.valid_host() or self.path != '/save' or self.headers.get('X-Review-Token') != token:
                return self.respond(b'Forbidden', 'text/plain', 403)
            try:
                size = int(self.headers.get('Content-Length', 0))
                if not 0 < size <= 100000:
                    raise ValueError('Invalid request size')
                store.save(json.loads(self.rfile.read(size)))
                self.respond(b'{"ok":true}')
            except (ValueError, KeyError, TypeError) as exc:
                self.respond(json.dumps({'error': str(exc)}).encode(), status=400)

    server = ThreadingHTTPServer(('127.0.0.1', 8765), Handler)
    print('Open http://127.0.0.1:8765 — Ctrl+C stops the server', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    serve()
