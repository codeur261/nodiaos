"""Persistent global settings and per-GGUF inference overrides."""
import hashlib
import os
from common import CFG, CURRENT, memory, read_json, require
from gguf import metadata, estimate, MIB

SETTINGS = CFG / 'engine.json'
GLOBAL = ('autostart', 'port', 'memory')
TYPES = ('f16', 'q8_0', 'q4_0')
OPTIONS = {'kv-k': TYPES, 'kv-v': TYPES, 'flash': ('auto', 'on', 'off'),
           'backend': ('auto', 'cpu', 'vulkan'), 'autostart': ('on', 'off'),
           'kv-device': ('auto', 'cpu'), 'shift': ('on', 'off'), 'cache-prompt': ('on', 'off')}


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
                  flash='auto', shift='off', temp=0.8, seed=-1, idle=0)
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


def parse(key, value, bounds):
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


def check_settings(values):
    require(values['port'] != 11434 or not (CFG / 'ollama.enabled').exists(),
            'Port 11434 réservé à la passerelle Ollama', 'Port 11434 reserved for the Ollama gateway')
    require(values['ubatch'] <= values['batch'], 'ubatch doit être ≤ batch', 'ubatch must be ≤ batch')
    require(values['kv-v'] == 'f16' or values['flash'] != 'off',
            'Le cache V quantifié exige Flash Attention', 'Quantized V cache requires Flash Attention')
    require(values['max-tokens'] <= values['context'],
            'max-tokens dépasse le contexte', 'max-tokens exceeds context')
    if CURRENT.is_file():
        info = metadata(CURRENT)
        plan = estimate(info, values)
        if plan:
            require(plan['kv'] < values['memory'] * MIB or values['backend'] == 'vulkan' and
                    values['kv-device'] == 'auto',
                    'Cache KV trop grand pour la limite RAM', 'KV cache exceeds RAM limit')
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
