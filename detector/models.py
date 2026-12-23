"""Explicit, checksum-verified inference profiles; never download or fall back."""
import hashlib

HASHES = {
    'elephant_v2': 'f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d',
    'coco': '0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1',
}


def validate_classes(profile, names):
    mapping = {int(k): str(v).strip().lower() for k, v in (names.items() if isinstance(names, dict) else enumerate(names))}
    if profile == 'elephant_v2' and mapping == {0: 'elephant'}:
        return [0]
    if profile == 'coco' and len(mapping) == 80 and mapping.get(20) == 'elephant':
        return [20]
    raise ValueError(f'Incompatible class mapping for {profile}; restore verified weights (detector/README.md)')


def load_model(config, factory=None):
    from pathlib import Path
    path, _ = config.model_path()
    actual = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if actual != HASHES[config.model_profile]:
        raise ValueError(f'{config.model_profile} checksum mismatch: {actual}. Restore verified best.pt; see detector/README.md. No fallback.')
    if factory is None:
        from ultralytics import YOLO
        factory = YOLO
    model = factory(path)
    return model, validate_classes(config.model_profile, model.names), actual
