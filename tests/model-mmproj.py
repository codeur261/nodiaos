"""Catalogue metadata, oversized warning and multimodal projector lifecycle.

Runs entirely on generated files and the offline catalogue; no network.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from fixture_gguf import create

sys.path.insert(0, 'board/aios/overlay/usr/lib/nodia')
catalog = Path('board/aios/overlay/etc/aios/models.json').read_text()
with patch.object(Path, 'read_text', return_value=catalog):
    import models


def capture(fn, *args):
    with patch('builtins.print') as out:
        fn(*args)
    return ' '.join(str(value) for call in out.call_args_list for value in call.args)


with tempfile.TemporaryDirectory(dir='work') as directory:
    root = Path(directory).resolve()
    models.CFG = root / 'cfg'
    models.DATA = root / 'data'
    models.MODELS = models.DATA / 'models'
    models.CURRENT = models.MODELS / 'current.gguf'
    models.RATE = models.CFG / 'download-kib'
    for path in (models.CFG, models.MODELS, models.DATA / 'downloads'):
        path.mkdir(parents=True)
    models.mounted = lambda path: None
    models.root = lambda: None

    assert set(models.CATALOG) == {'tiny', 'lfm2.5:350m', 'lfm2:350m', 'smolvlm:256m'}
    for key, item in models.CATALOG.items():
        text = capture(models.describe, key)
        assert item['params'] in text and item['kind'] in text, text
        assert item['terms'] in text, text
        assert str(item['context']) in text, text
    assert 'projecteur multimodal' in capture(models.describe, 'smolvlm:256m')

    small = root / 'fixture.gguf'
    create(small)
    with patch.object(models, 'memory_state', return_value={'MemAvailable': 64 * models.MIB}):
        warning = capture(models.warn_size, small.stat().st_size, small.name)
    assert 'Attention' in warning and 'swap' in warning, warning
    with patch.object(models, 'memory_state', return_value={'MemAvailable': 8192 * models.MIB}):
        assert capture(models.warn_size, small.stat().st_size, small.name) == ''

    models.manage('import', [str(small)])
    assert (models.MODELS / 'fixture.gguf').read_bytes() == small.read_bytes()
    models.manage('use', ['fixture.gguf'])
    assert models.CURRENT.is_symlink() and models.CURRENT.resolve().name == 'fixture.gguf'
    assert models.companion(models.MODELS / 'fixture.gguf').name == 'fixture.mmproj.gguf'

    projector = root / 'projector.gguf'
    shutil.copyfile(small, projector)
    models.manage('mmproj', [str(projector)])
    installed = models.companion(models.MODELS / 'fixture.gguf')
    assert installed.read_bytes() == projector.read_bytes()
    assert '[mmproj]' in capture(models.manage, 'list', [])
    try:
        models.manage('mmproj', [str(installed)])
    except ValueError as error:
        assert 'Même fichier' in str(error), error
    else:
        raise AssertionError('same projector accepted')
    models.manage('mmproj', ['off'])
    assert not installed.exists()

    second = models.MODELS / 'second.gguf'
    shutil.copyfile(small, second)
    models.companion(second).write_bytes(small.read_bytes())
    with patch('builtins.input', return_value='oui'):
        models.manage('rm', ['second.gguf'])
    assert not second.exists() and not models.companion(second).exists()
    print('Catalogue: params/kind/context/terms, size warning, import, mmproj attach/remove, rm OK')
