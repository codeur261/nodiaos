"""Bounded llama-bench runs for the active model, in the engine cgroup."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

from common import CURRENT, read_json, require, save, tr
from profiles import check_settings, profile_path


def fingerprint(values, gpu):
    model = CURRENT.resolve()
    def digest(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    cpu = Path('/proc/cpuinfo').read_text().split('\n\n')[0]
    cpu = [line for line in cpu.splitlines() if line.startswith(('model name', 'flags', 'microcode'))]
    versions = {}
    for pattern in ('bin/llama-bench', 'bin/llama-server', 'bin/libggml*.so*',
                    'lib/libllama*.so*', 'lib/libggml*.so*', 'lib/libvulkan*.so*',
                    'share/vulkan/icd.d/*.json'):
        for path in sorted(Path('/usr').glob(pattern)):
            target = path.resolve()
            if str(target) not in versions:
                versions[str(target)] = digest(target)
    signature = [3, os.uname().release, cpu, os.cpu_count(), versions, gpu,
                 model.as_posix(), digest(model),
                 profile_path().name, values]
    return hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()


def benchmark(values, vk, build_opts, isolate, timeout):
    opts, env = build_opts(vk, values)
    opts += ['-p', '32', '-n', '8', '-r', '2', '-o', 'json', '-b', str(values['batch']),
             '-ub', str(values['ubatch']), '-ctk', values['kv-k'], '-ctv', values['kv-v'],
             '-nkvo', str(int(values['kv-device'] == 'cpu')), '-fa', values['flash']]
    if vk:
        opts += ['-v', '-dev', 'Vulkan0']
    else:
        opts += ['--load-mode', 'mmap']
    run = subprocess.run(['llama-bench', *opts], preexec_fn=isolate, env=env, timeout=timeout,
                         stdin=subprocess.DEVNULL, capture_output=True, check=True)
    if vk:
        require(re.search(rb'offloaded [1-9]\d*/\d+ layers to GPU', run.stderr),
                'Déport Vulkan non confirmé', 'Vulkan offload not confirmed')
    rows = json.loads(run.stdout)
    prompt, = [float(r['avg_ts']) for r in rows if r['n_prompt'] == 32 and r['n_gen'] == 0]
    gen, = [float(r['avg_ts']) for r in rows if r['n_gen'] == 8 and r['n_prompt'] == 0]
    require(all(math.isfinite(v) and v > 0 for v in (prompt, gen)), 'Mesure invalide', 'Invalid benchmark')
    return dict(prompt=prompt, generation=gen, seconds=32 / prompt + 8 / gen)


def select(values, gpu, build_opts, isolate, *, force=False):
    path = profile_path().with_suffix('.bench.json')
    key = fingerprint(values, gpu)
    if not force:
        cached = read_json(path)
        if cached.get('key') == key and cached.get('selected') in ('cpu', 'vulkan'):
            print(tr('Mesure réutilisée :', 'Cached benchmark:'), cached['selected'])
            return bool(gpu and cached['selected'] == 'vulkan')
        if not gpu:
            return False
    results = {}
    for vk in ([False, True] if gpu else [False]):
        try:
            results['vulkan' if vk else 'cpu'] = benchmark(values, vk, build_opts, isolate, 30)
        except (subprocess.SubprocessError, ValueError, KeyError, OSError) as error:
            print('Vulkan' if vk else 'CPU', tr('mesure impossible :', 'benchmark failed:'), type(error).__name__)
    if not results:
        require(not force, 'Échec du benchmark', 'Benchmark failed')
        return False
    best = min(results, key=lambda name: results[name]['seconds'])
    save(path, json.dumps(dict(key=key, selected=best, results=results)))
    for name, row in results.items():
        print(f"{name}: prompt {row['prompt']:.2f} | generation {row['generation']:.2f} tokens/s")
    print(tr('Mesure enregistrée :', 'Benchmark saved:'), best, flush=True)
    return best == 'vulkan'


def tune(values, build_opts, isolate):
    # One change at a time, to avoid an unbounded Cartesian product.
    best = values.copy()
    best_time = float('inf')
    deadline = time.monotonic() + 120
    for changes in ({}, {'threads': 1}, {'threads': min(os.cpu_count() or 1, 8)},
                    {'batch': 128, 'ubatch': 64}, {'batch': 512, 'ubatch': 256},
                    {'kv-k': 'q8_0', 'kv-v': 'q8_0'}, {'kv-k': 'q4_0', 'kv-v': 'q4_0'}):
        remaining = deadline - time.monotonic()
        if remaining < 1:
            break
        candidate = {**best, **changes}
        if changes and candidate == best:
            continue
        try:
            check_settings(candidate)
            score = benchmark(candidate, values['backend'] == 'vulkan', build_opts, isolate, min(30, remaining))
        except (subprocess.SubprocessError, ValueError, KeyError, OSError):
            continue
        print(changes, f"{score['generation']:.2f} tokens/s", flush=True)
        if score['seconds'] < best_time:
            best_time, best = score['seconds'], candidate
    require(math.isfinite(best_time), 'Aucune mesure valide', 'No valid benchmark')
    return {key: best[key] for key in ('threads', 'batch', 'ubatch', 'kv-k', 'kv-v')}
