"""Run the target's userspace in a disposable mount namespace, not a full boot."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from fixture_gguf import create

parser = argparse.ArgumentParser()
parser.add_argument('--target', type=Path, default=Path('output-cpu/target'))
parser.add_argument('--plugin', type=Path, help='explicit development backend override')
parser.add_argument('--intel', action='store_true', help='require real Intel Vulkan offload')
args = parser.parse_args()
target = args.target.resolve()
cmd = ['bwrap', '--unshare-all', '--die-with-parent', '--ro-bind', target, '/',
       '--dev', '/dev', '--proc', '/proc', '--ro-bind', '/sys', '/sys', '--tmpfs', '/tmp',
       '--clearenv', '--setenv', 'HOME', '/tmp', '--setenv', 'XDG_RUNTIME_DIR', '/tmp',
       '--setenv', 'PATH', '/usr/bin:/bin', '--chdir', '/tmp']


def identify(path):
    with path.open('rb') as stream:
        print(hashlib.file_digest(stream, 'sha256').hexdigest(), path, flush=True)


def run(*command, vk=False):
    env = ['--setenv', 'GGML_VK_VISIBLE_DEVICES', '0' if vk else '']
    result = subprocess.run([*cmd, *env, *command], capture_output=True, timeout=150)
    print(result.stderr.decode(errors='replace'), flush=True)
    result.check_returncode()
    return result


for name in ('usr/bin/llama-bench', 'usr/lib/libllama-bench-impl.so', 'usr/lib/libggml.so'):
    identify(target / name)
if args.plugin:
    identify(args.plugin)
    # GGML discovers plugins next to the executable. Stage only bind mounts
    # in the private tmpfs, leaving the Buildroot target read-only.
    cmd.extend(['--dir', '/tmp/bin', '--setenv', 'PATH', '/tmp/bin:/usr/bin:/bin'])
    for binary in [target / 'usr/bin/llama-bench', *(target / 'usr/bin').glob('libggml-cpu*.so')]:
        cmd.extend(['--ro-bind', binary, '/tmp/bin/' + binary.name])
    cmd.extend(['--ro-bind', args.plugin.resolve(), '/tmp/bin/libggml-vulkan.so'])
    run('python3', '-I', '-c', 'import ctypes; ctypes.CDLL("/tmp/bin/libggml-vulkan.so").ggml_backend_init')
    print('Target loader: Vulkan module and ggml_backend_init resolved', flush=True)
if args.intel:
    render = Path('/dev/dri/renderD128')
    if not os.access(render, os.R_OK | os.W_OK):
        raise PermissionError(f'No render access: {render}')
    cmd += ['--dev-bind', render, render]
    identify(target / 'usr/lib/libvulkan_intel.so')
    summary = run('vulkaninfo', '--summary').stdout.decode()
    print(summary, flush=True)
    assert re.search(r'GPU0:\s.*?vendorID\s*=\s*0x8086\b', summary.split('GPU1:')[0], re.S)
    assert 'PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU' in summary.split('GPU1:')[0]

with tempfile.TemporaryDirectory(dir='work') as folder:
    model = Path(folder).resolve() / 'test.gguf'
    create(model)
    identify(model)
    cmd.extend(['--ro-bind', model, '/tmp/test.gguf'])
    for vk in ([False, True] if args.intel else [False]):
        device = ['-dev', 'Vulkan0', '-v'] if vk else ['--load-mode', 'mmap']
        result = run('llama-bench', '-m', '/tmp/test.gguf', '-ngl', '99' if vk else '0',
                     '-t', '2', '-p', '32', '-n', '8', '-r', '2', '-o', 'json',
                     '-b', '256', '-ub', '128', '-ctk', 'f16', '-ctv', 'f16',
                     '-nkvo', '0', '-fa', 'auto', *device, vk=vk)
        if vk:
            assert re.search(rb'offloaded [1-9]\d*/\d+ layers to GPU', result.stderr)
            assert b'Vulkan0' in result.stderr
        rows = json.loads(result.stdout)
        assert {(r['n_prompt'], r['n_gen']) for r in rows} == {(32, 0), (0, 8)}
        for row in rows:
            assert row['avg_ts'] > 0
            print('Vulkan' if vk else 'CPU', row['n_prompt'], row['n_gen'], row['avg_ts'], 'tokens/s')
    if args.plugin and not args.intel:
        failed = subprocess.run([*cmd, 'llama-bench', '-m', '/tmp/test.gguf', '-dev', 'Vulkan0',
                                 '-ngl', '99', '-n', '8', '-p', '0', '-r', '1'],
                                capture_output=True, timeout=30)
        print(failed.stderr.decode(errors='replace')[:700])
        assert failed.returncode > 0 and b'Vulkan0' in failed.stderr
        print('Forced Vulkan refused with no render node:', failed.returncode)
