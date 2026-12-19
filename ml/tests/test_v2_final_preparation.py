"""Guard frozen revision, Colab paths and common evaluation behavior."""
import ast
import json
from pathlib import Path

from ml.scripts.evaluate_custom import verify_custom_single_class
from ml.scripts.evaluate_three_models import summarize
from ml.scripts.manifest import ML_DIR


def test_v2_notebook_isolated_and_syntax_valid():
    notebook = json.loads((ML_DIR / 'notebooks/train_suchana_elephant_v2.ipynb').read_text())
    assert notebook['nbformat'] == 4
    code = '\n'.join(''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'code')
    assert 'elephant_v1' not in code
    assert 'elephant_v2_run1' in code
    assert 'EXPECTED_WEIGHTS_SHA256' in code
    assert "if run_dir.exists():" in code
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code':
            ast.parse('\n'.join(line for line in cell['source'] if not line.startswith('%')))
            assert not cell['outputs']


def test_absent_subgroup_is_not_performance():
    result = summarize([], {}, {}, 0.35)
    assert result['subgroups']['asian_elephant'] == {'sample_images': 0, 'metrics': None}
    assert result['sequence_level_recall']['recall'] is None
    assert verify_custom_single_class({0: 'elephant'}) == 0


def test_package_revision_configuration():
    report = json.loads((ML_DIR / 'results/colab_package_v2_manifest.json').read_text())
    assert report['revision'] == 'r1'
    assert report['train_images'] == report['train_labels'] == 2971
    assert report['val_images'] == report['val_labels'] == 697
    assert Path(report['zip_path']).name == 'suchana_elephant_v2_training.zip'
