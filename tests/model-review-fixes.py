"""Verify the independent-review objections are fixed. No network, no engine."""
import contextlib
import io
import struct
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, 'board/aios/overlay/usr/lib/nodia')
catalog = Path('board/aios/overlay/etc/aios/models.json').read_text()
with patch.object(Path, 'read_text', return_value=catalog):
    import models
import profiles


def fixture(path):
    path.write_bytes(struct.pack('<4sIQQ', b'GGUF', 3, 1, 1) + bytes(128))
    models.check(path)


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    models.CFG, models.DATA, models.MODELS = base / 'cfg', base / 'data', base / 'data/models'
    models.CURRENT = models.MODELS / 'current.gguf'
    models.MODELS.mkdir(parents=True)
    models.CFG.mkdir()
    models.root = lambda: None
    models.mounted = lambda _: None

    # R1: model recommend must not raise NameError for memory.
    try:
        models.manage('recommend', [])
    except NameError:
        raise AssertionError('R1 regression: memory not imported')

    # R2: removing foo.gguf must not delete foo.mmproj.gguf when it is active.
    first = models.MODELS / 'foo.gguf'
    second = models.MODELS / 'foo.mmproj.gguf'
    fixture(first)
    fixture(second)
    models.CURRENT.symlink_to(second.name)
    try:
        with patch('builtins.input', return_value='oui'):
            models.manage('rm', ['foo.gguf'])
    except ValueError as error:
        assert 'Projecteur actif' in str(error), error
    else:
        raise AssertionError('R2 regression: active projector deleted')
    assert second.is_file() and first.is_file(), (first.exists(), second.exists())
    models.CURRENT.unlink()

    # R3: a corrupt existing half must be verified even when its sibling is absent.
    item = models.CATALOG['smolvlm:256m']
    main = models.path_for('smolvlm:256m')
    main.write_bytes(b'corrupt preexisting file')
    try:
        with patch.object(models, 'warn_size'):
            models.pull('smolvlm:256m')
    except ValueError as error:
        assert any(word in str(error) for word in ('invalide', 'tronqué', 'Taille')), error
    else:
        raise AssertionError('R3 regression: corrupt present half accepted')
    assert not models.companion(main).exists()
    main.unlink()

    # R4: the active model cannot be its own projector.
    fixture(main)
    with patch.object(models, 'warn_size'):
        models.manage('use', [main.name])
    try:
        models.manage('mmproj', [str(main)])
    except ValueError as error:
        assert 'projecteur' in str(error).lower(), error
    else:
        raise AssertionError('R4 regression: active model accepted as projector')
    assert not models.companion(main).exists()

    # R5: a symlinked companion is never followed.
    outside = base / 'outside.gguf'
    fixture(outside)
    models.companion(main).symlink_to(outside)
    assert models.projector(main) is None, 'R5 regression: symlink followed'
    models.companion(main).unlink()
    # R5b: download() refuses a symlinked target (pull uses it for both halves).
    link = models.MODELS / 'linked.gguf'
    link.symlink_to(outside)
    try:
        models.download({'bytes': 1, 'sha256': '0' * 64}, link)
    except ValueError as error:
        assert 'Lien' in str(error) or 'link' in str(error).lower(), error
    else:
        raise AssertionError('R5b regression: download followed a symlink')
    link.unlink()
    # R5c: rm refuses a directory companion before deleting the model.
    dirmodel = models.MODELS / 'dirfoo.gguf'
    fixture(dirmodel)
    models.companion(dirmodel).mkdir()
    try:
        with patch('builtins.input', return_value='oui'):
            models.manage('rm', ['dirfoo.gguf'])
    except ValueError as error:
        assert 'répertoire' in str(error).lower() or 'directory' in str(error).lower(), error
    else:
        raise AssertionError('R5c regression: directory companion allowed partial deletion')
    assert dirmodel.is_file(), 'model deleted despite directory companion'
    models.companion(dirmodel).rmdir()
    dirmodel.unlink()

    # R6: a 0600 template is not readable by the engine account.
    profiles.CFG, profiles.DATA = models.CFG, models.DATA
    private = profiles.CFG / 'private.jinja'
    private.write_text('{{ messages }}')
    private.chmod(0o600)
    try:
        profiles.template(str(private))
    except ValueError as error:
        assert 'illisible' in str(error) or 'unreadable' in str(error).lower(), error
    else:
        raise AssertionError('R6 regression: 0600 template accepted')
    # R6b: a world-readable file under a non-traversable parent is rejected.
    sub = models.CFG / 'closed' / 'tpl.jinja'
    sub.parent.mkdir()
    sub.write_text('{{ messages }}')
    sub.chmod(0o644)
    sub.parent.chmod(0o700)
    try:
        profiles.template(str(sub))
    except ValueError as error:
        assert 'illisible' in str(error) or 'unreadable' in str(error).lower(), error
    else:
        raise AssertionError('R6b regression: non-traversable parent accepted')
    # R6c: parse() stores the resolved path, so the engine opens what was checked.
    real_dir = models.DATA / 'real'
    real_dir.mkdir()
    (real_dir / 't.jinja').write_text('{{ messages }}')
    (real_dir / 't.jinja').chmod(0o644)
    link_dir = models.DATA / 'lnk'
    link_dir.symlink_to(real_dir)
    stored = profiles.parse('chat-template', str(link_dir / 't.jinja'), None)
    assert stored == str((real_dir / 't.jinja').resolve()), stored
    link_dir.unlink()
    (real_dir / 't.jinja').unlink()
    real_dir.rmdir()

    # R7: pull warns about the combined model + projector size.
    sizes = []
    with patch.object(models, 'warn_size', side_effect=lambda size, name: sizes.append(size)), \
            patch.object(models, 'download'), patch('builtins.input', return_value='oui'):
        models.pull('smolvlm:256m')
    assert sizes and sizes[0] == item['bytes'] + item['mmproj']['bytes'], sizes
    main.unlink(missing_ok=True)
    models.companion(main).unlink(missing_ok=True)

print('R1-R7 fixes verified: no NameError, active projector guarded, corrupt half '
      'rejected, model-as-projector rejected, symlink ignored in accessor/download, '
      'directory companion refused, 0600 and non-traversable parent rejected, '
      'combined size warned')
