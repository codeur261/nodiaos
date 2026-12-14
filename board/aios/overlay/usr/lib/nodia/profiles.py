"""Persistent global settings and per-GGUF inference overrides."""
import hashlib
import os
import re
from pathlib import Path
from common import CFG, CURRENT, DATA, memory, read_json, require
from gguf import metadata, estimate, MIB

SETTINGS = CFG / 'engine.json'
GLOBAL = ('autostart', 'port', 'memory')
TYPES = ('f16', 'q8_0', 'q4_0')
OPTIONS = {'kv-k': TYPES, 'kv-v': TYPES, 'flash': ('auto', 'on', 'off'),
           'backend': ('auto', 'cpu', 'vulkan'), 'autostart': ('on', 'off'),
           'kv-device': ('auto', 'cpu'), 'shift': ('on', 'off'), 'cache-prompt': ('on', 'off'),
           'embeddings': ('on', 'off'), 'pooling': ('auto', 'none', 'mean', 'cls', 'last', 'rank'),
           'jinja': ('on', 'off')}
TEMPLATE_NAME = re.compile(r'[a-z0-9][a-z0-9._-]{0,39}\Z')


def profile_path():
    require(CURRENT.is_file(), 'Sélectionnez un modèle', 'Select a model')
    path = CURRENT.resolve()
    digest = hashlib.sha256(os.fsencode(path))
    with path.open('rb') as f:
        digest.update(str(os.fstat(f.fileno()).st_size).encode())
        digest.update(f.read(65536))
    return CFG / ('profile-' + digest.hexdigest() + '.json')


def defaults():
    ram = memory()
    maximum = max(128, ram - max(768, ram // 4))
    cores = os.cpu_count() or 1
    values = dict(context=512, threads=min(cores, 4), port=8080, memory=maximum,
                  backend='auto', autostart='on', batch=256, ubatch=128, parallel=1,
                  flash='auto', shift='off', temp=0.8, seed=-1, idle=0,
                  embeddings='off', pooling='mean', jinja='on', **{'chat-template': 'auto'})
    values.update({'kv-k': 'f16', 'kv-v': 'f16', 'kv-device': 'auto', 'gpu-layers': 99,
                   'threads-batch': min(cores, 4), 'top-k': 40, 'top-p': .95,
                   'min-p': .05, 'repeat-penalty': 1.0, 'max-tokens': 128, 'cache-prompt': 'on'})
    bounds = dict(context=(128, 1048576), threads=(1, cores), port=(1024, 65535),
                  memory=(128, maximum), batch=(1, 8192), ubatch=(1, 8192), parallel=(1, 16),
                   temp=(0., 5.), seed=(-1, 4294967295), idle=(0, 86400))
    bounds.update({'threads-batch': (1, cores), 'gpu-layers': (1, 2048), 'top-k': (0, 10000),
                   'top-p': (0., 1.), 'min-p': (0., 1.), 'repeat-penalty': (0., 5.),
                   'max-tokens': (1, 1048576)})
    return values, bounds


def _world_readable(path, root):
    """Conservative preflight: the file is other-readable and every directory
    from its parent up to and including ``root`` is other-executable, so the
    engine account ``aios`` can open it. ACLs and owner/group rules are not
    emulated here; a group-readable 0640 file is not accepted (chmod 0644)."""
    try:
        if not path.stat().st_mode & 0o004:
            return False
        current = path.parent
        while True:
            if not current.stat().st_mode & 0o001:
                return False
            if current == root:
                return True
            current = current.parent
    except OSError:
        return False


def template(value):
    """Accept a built-in template name or a small, readable file under CFG/DATA."""
    require(value == 'auto' or TEMPLATE_NAME.match(value) or (
        len(value) <= 200 and value.isprintable() and Path(value).is_absolute()),
        'Modèle de conversation : auto, nom ou /cfg/aios/… /data/…',
        'Chat template: auto, name or /cfg/aios/… /data/…')
    if value == 'auto' or TEMPLATE_NAME.match(value):
        return value
    path = Path(value)
    resolved = path.resolve()
    root = next((base for base in (CFG, DATA) if resolved.is_relative_to(base.resolve())), None)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536
            and root is not None and _world_readable(resolved, root.resolve()),
            'Modèle de conversation illisible', 'Unreadable chat template')
    return str(resolved)


def parse(key, value, bounds):
    if key == 'chat-template':
        # Syntax only: a file removed after being selected must not prevent
        # `ai set chat-template auto` from repairing the configuration.
        require(value == 'auto' or TEMPLATE_NAME.match(value) or (
            len(value) <= 200 and value.isprintable() and Path(value).is_absolute()),
            'Modèle de conversation : auto, nom ou /cfg/aios/… /data/…',
            'Chat template: auto, name or /cfg/aios/… /data/…')
        if value == 'auto' or TEMPLATE_NAME.match(value):
            return value
        # Store the resolved path: it is what check_settings validates and
        # what the engine opens, so no symlinked component can diverge.
        return str(Path(value).resolve())
    if key in OPTIONS:
        require(value in OPTIONS[key], 'Choix : ' + ', '.join(OPTIONS[key]),
                'Options: ' + ', '.join(OPTIONS[key]))
        return value
    require(key in bounds, 'Paramètre inconnu : aide ai', 'Unknown setting: help ai')
    low, high = bounds[key]
    value = type(low)(value)
    require(low <= value <= high, f'Plage : {low}..{high}', f'Range: {low}..{high}')
    return value


def config(*, replace=None):
    def load(path):
        return replace[1].copy() if replace and replace[0] == path else read_json(path)

    values, bounds = defaults()
    stored = load(SETTINGS)
    if CURRENT.is_file():
        stored.update({k: v for k, v in load(profile_path()).items() if k not in GLOBAL})
    for key, value in stored.items():
        if key in values:
            if key in ('threads', 'threads-batch', 'memory'):
                value = min(value, bounds[key][1])
            values[key] = parse(key, value, bounds)
    return values, bounds


def check_settings(values, *, enforce_memory=True):
    require(values['ubatch'] <= values['batch'], 'ubatch doit être ≤ batch', 'ubatch must be ≤ batch')
    require(values['kv-v'] == 'f16' or values['flash'] != 'off',
            'Le cache V quantifié exige Flash Attention', 'Quantized V cache requires Flash Attention')
    require(values['max-tokens'] <= values['context'],
            'max-tokens dépasse le contexte', 'max-tokens exceeds context')
    template(values['chat-template'])
    require('/' not in values['chat-template'] or values['jinja'] == 'on',
            'Un modèle de conversation externe exige jinja on',
            'An external chat template requires jinja on')
    if CURRENT.is_file():
        info = metadata(CURRENT)
        plan = estimate(info, values)
        if enforce_memory:
            # Auto must also fit the CPU fallback. Only explicit GPU offload
            # can exclude the KV cache from the host budget.
            needed = plan['total'] if plan else info['weights']
            if plan and values['backend'] == 'vulkan' and values['gpu-layers'] > info['block_count']:
                # Full offload requested, including the output layer. Actual
                # GPU residency still depends on the model and driver.
                needed = plan['scratch']
                if values['kv-device'] == 'cpu':
                    needed += plan['kv']
            limit = values['memory']
            mib = (needed + MIB - 1) // MIB
            require(needed <= limit * MIB,
                    f'RAM estimée : {mib} Mio, limite : {limit} Mio. Voir ai estimate.',
                    f'Estimated RAM: {mib} MiB, limit: {limit} MiB. See ai estimate.')
        return info


def options(values, *, server):
    count = values['parallel'] if server else 1
    slot = values['context']
    args = ['-c', str(((slot + 255) // 256) * 256 * count if server else slot), '--no-warmup']
    if server:
        args += ['--parallel', str(count), '--no-kv-unified', '--kv-unified-per-slot', str(slot)]
        args += ['--metrics', '--cache-prompt' if values['cache-prompt'] == 'on' else '--no-cache-prompt']
        if values['idle']:
            args += ['--sleep-idle-seconds', str(values['idle'])]
        if values['embeddings'] == 'on':
            args += ['--embeddings']
            if values['pooling'] != 'auto':
                args += ['--pooling', values['pooling']]
    args += ['--jinja' if values['jinja'] == 'on' else '--no-jinja']
    if values['chat-template'] != 'auto':
        flag = 'chat-template-file' if '/' in values['chat-template'] else 'chat-template'
        args += ['--' + flag, values['chat-template']]
    for key, flag in [('kv-k', 'cache-type-k'), ('kv-v', 'cache-type-v'), ('flash', 'flash-attn'),
                      ('batch', 'batch-size'), ('ubatch', 'ubatch-size'), ('threads-batch', 'threads-batch'),
                      ('temp', 'temp'), ('top-p', 'top-p'), ('top-k', 'top-k'), ('min-p', 'min-p'),
                      ('repeat-penalty', 'repeat-penalty'), ('max-tokens', 'n-predict')]:
        args.extend(['--' + flag, str(values[key])])
    if values['seed'] != -1:
        args += ['--seed', str(values['seed'])]
    args.append('--context-shift' if values['shift'] == 'on' else '--no-context-shift')
    if values['kv-device'] == 'cpu':
        args.append('--no-kv-offload')
    return args
