"""Recover a deleted chat template through ai set, without VM or build outputs.

Host identity, memory, mounts and service discovery/control are mocked.
Parsing, candidate validation, profile selection and atomic configuration
writes use the production code.
The generated GGUF contains metadata only and is never used for inference.
"""
import json
import struct
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, 'board/aios/overlay/usr/lib/nodia')
catalog = Path('board/aios/overlay/etc/aios/models.json').read_text()
with patch.object(Path, 'read_text', return_value=catalog):
    import engine
import profiles


def metadata_fixture(path):
    def string(value):
        data = value.encode()
        return struct.pack('<Q', len(data)) + data

    path.write_bytes(struct.pack('<4sIQQ', b'GGUF', 3, 1, 1)
                     + string('general.architecture') + struct.pack('<I', 8)
                     + string('llama') + bytes(64))


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('Invalid configuration accepted')


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    cfg, data = root / 'cfg/aios', root / 'data'
    cfg.mkdir(parents=True)
    data.mkdir()
    current = data / 'current.gguf'
    settings = cfg / 'engine.json'
    template = data / 'conversation.jinja'
    with ExitStack() as stack:
        for module in (profiles, engine):
            for key, value in dict(CFG=cfg, DATA=data, CURRENT=current, SETTINGS=settings).items():
                stack.enter_context(patch.object(module, key, value))
        stack.enter_context(patch.object(profiles, 'memory', return_value=4096))
        stack.enter_context(patch.object(engine, 'root'))
        stack.enter_context(patch.object(engine, 'mounted'))
        stack.enter_context(patch.object(engine, 'swap_active', return_value=False))
        stack.enter_context(patch.object(engine, 'vulkan_gpu', return_value=None))

        # With no selected model, repair the persistent global configuration.
        # Repeat with model overrides and explicit --global, stopped/running.
        cases = [(False, False, False)] + [
            (True, global_scope, running)
            for global_scope in (False, True) for running in (False, True)]
        for selected, global_scope, running in cases:
            settings.unlink(missing_ok=True)
            if selected:
                metadata_fixture(current)
            path = settings if not selected or global_scope else profiles.profile_path()
            template.write_text('{{ messages }}')
            template.chmod(0o644)
            original = {'chat-template': str(template), 'jinja': 'on', 'temp': 0.7}
            path.write_text(json.dumps(original))
            profiles.check_settings(profiles.config()[0])
            template.unlink()
            # Loading remains possible; runtime validation must still reject it.
            values, bounds = profiles.config()
            assert values['chat-template'] == str(template)
            reject(profiles.check_settings, values)
            reject(profiles.parse, 'chat-template', 'invalid name', bounds)
            reject(profiles.parse, 'chat-template', '/data/bad\nname', bounds)
            before = path.read_bytes()
            prefix = ['--global'] if global_scope else []
            with patch.object(engine, 'members', return_value=[123] if running else []), \
                    patch.object(engine, 'launch') as launch, patch('builtins.print'):
                # An unrelated update cannot silently bypass the missing file.
                reject(engine.configure, 'set', prefix + ['temp', '0.9'])
                assert path.read_bytes() == before
                launch.assert_not_called()
                engine.configure('set', prefix + ['chat-template', 'auto'])
                if running:
                    launch.assert_called_once()
                    action, args, candidate = launch.call_args.args
                    assert (action, args) == ('restart', [])
                    assert candidate['chat-template'] == 'auto'
                    profiles.check_settings(candidate)
                else:
                    launch.assert_not_called()
            stored = json.loads(path.read_text())
            assert stored == {**original, 'chat-template': 'auto'}, stored
            repaired = profiles.config()[0]
            profiles.check_settings(repaired)
            options = profiles.options(repaired, server=True)
            assert '--chat-template-file' not in options and '--chat-template' not in options
            print(f'Recovery OK: selected={selected}, global={global_scope}, running={running}')
            path.unlink()
    print('Deleted chat-template recovery: 5 cases OK; no VM, network or build outputs')
