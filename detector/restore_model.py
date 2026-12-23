"""Restore only verified v2 best.pt from a locally supplied Colab results archive."""
import argparse
import hashlib
import zipfile
from pathlib import Path

from detector.config import DETECTOR_DIR
from detector.models import HASHES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    target = DETECTOR_DIR.parent / 'ml/models/elephant_v2/weights/best.pt'
    with zipfile.ZipFile(args.archive) as archive:
        if archive.namelist().count('weights/best.pt') != 1:
            raise ValueError('Archive must contain exactly one weights/best.pt')
        data = archive.read('weights/best.pt')
    if hashlib.sha256(data).hexdigest() != HASHES['elephant_v2']:
        raise ValueError('Archive best.pt does not match the verified v2 artifact')
    if target.exists() and target.read_bytes() != data:
        raise FileExistsError(f'Preserve/rename existing differing file first: {target}')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f'Verified elephant_v2 restored: {target}')


if __name__ == '__main__':
    main()
