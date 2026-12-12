"""Offline M1-M8 integration fixture, not a bootloader or release-image test.

Boot the existing Buildroot kernel and SquashFS directly, binding the current
memory/storage scripts over that read-only system from a temporary initramfs.
Only generated regular files are attached to QEMU. No loop devices or sudo.
"""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import pexpect
from fixture_gguf import create

BASE = Path('output-cpu/images/aios')
OVERLAY = Path('board/aios/overlay')
MIB = 1024**2
PORT = 2287
PROFILES = sys.argv[1:] == ['--profiles']


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def disk(path, gib, labels):
    with path.open('xb') as f:
        f.truncate(gib * 1024 * MIB)
    opts = []
    for i, (label, mb) in enumerate(labels, 1):
        end = f'+{mb}M' if mb else '0'
        opts += ['-n', f'{i}:0:{end}', '-c', f'{i}:{label}']
    if opts:
        run('sgdisk', *opts, path, stdout=subprocess.DEVNULL)
        table = json.loads(subprocess.check_output(['sfdisk', '--json', path]))['partitiontable']
        return {p['name']: p for p in table['partitions']}


def ext4(path, part, contents):
    run('mkfs.ext4', '-q', '-F', '-b', '4096', '-E', f"offset={part['start'] * 512},nodiscard",
        '-d', contents, path, str(part['size'] // 8))


def fixture(root):
    init = root / 'initfs'
    init.mkdir()
    run('cpio', '-id', '--quiet', '--no-absolute-filenames', cwd=init,
        input=gzip.decompress((BASE / 'initramfs.cpio.gz').read_bytes()))
    script = init / 'init'
    marker = 'for dir in proc sys dev run; do'
    assert script.read_text().count(marker) == 1
    mounts = ['/usr/lib/nodia', '/etc/init.d', '/usr/bin/nodia', '/usr/sbin/aios-setup']
    qa = init / 'qa'
    shutil.copytree('output-cpu/target/etc/init.d', qa / 'etc/init.d', symlinks=True)
    shutil.copytree(OVERLAY / 'etc/init.d', qa / 'etc/init.d', dirs_exist_ok=True)
    shutil.copytree(OVERLAY / 'usr/lib/nodia', qa / 'usr/lib/nodia', ignore=shutil.ignore_patterns('__pycache__'))
    if PROFILES:
        # llama.cpp maps allocator details to level 4 (trace). Keep that
        # verbosity confined to this synthetic guest, never user prompts.
        with (qa / 'usr/lib/nodia/profiles.py').open('a') as f:
            f.write('\n_base_options = options\ndef options(values, *, server):\n'
                    '    return _base_options(values, server=server) + ["--verbosity", "4"]\n')
    shutil.copyfile('tests/memory_faults.py', qa / 'usr/lib/nodia/memory_faults.py')
    for name, src in zip(mounts[2:], [OVERLAY / 'usr/bin/nodia', 'package/aios-installer/files/aios-setup']):
        dest = qa / name[1:]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    inject = '/bin/busybox cp -a /qa /run/qa || rescue copy\n' + ''.join(
        f'mount -o bind /run/qa{p} /newroot{p} || rescue bind\n' for p in mounts)
    script.write_text(script.read_text().replace(marker, inject + marker))
    files = sorted(str(p.relative_to(init)) for p in init.rglob('*'))
    packed = run('cpio', '-o', '-H', 'newc', '--quiet', '--owner=0:0', cwd=init,
                 input=('\n'.join(files) + '\n').encode(), stdout=subprocess.PIPE)
    (root / 'fixture.gz').write_bytes(gzip.compress(packed.stdout, mtime=0))


def ssh_args(root):
    return ['-oBatchMode=yes', '-oIdentitiesOnly=yes', '-oConnectTimeout=10',
                 '-oStrictHostKeyChecking=accept-new', '-oUserKnownHostsFile=' + str(root / 'hosts'),
                 '-i', str(root / 'id'), '-p', str(PORT), 'aios@127.0.0.1']


def ssh(root):
    result = run('ssh', *ssh_args(root), 'id -un', stdout=subprocess.PIPE)
    assert result.stdout.strip() == b'aios'
    print('SSH aios OK', flush=True)


def boot(root, table, phase, log):
    args = ['-accel', 'tcg', '-cpu', 'qemu64', '-m', '4096', '-smp', '2', '-machine', 'q35',
            '-display', 'none', '-serial', 'stdio', '-no-reboot', '-kernel', str(BASE / 'vmlinuz'),
            '-initrd', str(root / 'fixture.gz'), '-netdev', f'user,id=n,restrict=on,hostfwd=tcp:127.0.0.1:{PORT}-:22',
            '-device', 'virtio-net-pci,netdev=n']
    line = 'console=ttyS0 quiet aios.slot=A'
    for key, label in [('root', 'SYS_A'), ('aios.data', 'DATA'), ('aios.cfg', 'CFG'), ('aios.esp', 'ESP')]:
        line += f" {key}=PARTUUID={table[label]['uuid'].lower()}"
    if phase == 'live':
        line += ' aios.live=1'
    args.extend(['-append', line])
    for name in ['system', 'blank', 'small', 'library']:
        args.extend(['-drive', f'file={root/name},format=raw,if=virtio'])
    vm = pexpect.spawn('qemu-system-x86_64', args, timeout=120)
    vm.logfile_read = log

    def cmd(text, expect='', success=True, answer=None):
        vm.sendline((text + '; echo __status=$?').encode())
        if answer:
            assert vm.expect([rb'\[oui/non\]', rb'__status=\d+\r']) == 0, vm.before[-300:]
            vm.sendline(answer.encode())
        vm.expect(rb'__status=(\d+)\r')
        output = vm.before.decode(errors='replace').replace('\r', '')
        rc = int(vm.match[1])
        assert (rc == 0) == success and expect in output, (text, rc, output[-900:])
        vm.expect_exact(b'# ')
        return output

    fault = 'python3 -I /usr/lib/nodia/memory_faults.py '

    try:
        print('Boot:', phase, flush=True)
        if vm.expect([b'Guide local', b'recovery shell', b'Kernel panic']):
            raise RuntimeError(vm.before[-700:])
        vm.expect_exact(b'# ')
        if phase == 'live':
            cmd('test $(wc -l </proc/swaps) -eq 1')
            cmd('ram swap 1 50', 'installation', False)
        else:
            gib = 2 if phase == 'resized' else 16
            cmd('cat /proc/swaps', '/data/.aios-swap')
            cmd('python3 -I -c \'import os;s=os.stat("/data/.aios-swap");print(s.st_size,oct(s.st_mode&511))\'',
                f'{gib * 1024 * MIB} 0o600')
            cmd('cat /proc/sys/vm/swappiness', '60' if gib == 16 else '35')
            if phase in ('default', 'profiles'):
                cmd('sshctl import /cfg/test.pub')
            ssh(root)
        listed = cmd('install-os list', '/dev/vdb')
        assert '/dev/vda' not in listed and '/dev/vdc' not in listed, listed
        if phase == 'profiles':
            cmd('model disk /dev/vdd1', 'model list', answer='oui')
            cmd('model use disk:fixture.gguf', 'context=512 x 1')
            cmd('ai estimate', 'KV=0.12 MiB')
            cmd('ai set context 4096', 'Contexte maximal', False)
            cmd('ai set context 1024', 'context=1024 x 1')
            cmd('ai set parallel 2', 'context=1024 x 2')
            cmd('ai set flash on', 'HTTP OK')
            for fmt in ['f16', 'q8_0', 'q4_0']:
                cmd('ai set kv ' + fmt)
                cmd('api test Once', 'tokens: 8')
                logline = cmd("grep 'cells, .*K (' /data/logs/llama-server.log | tail -1")
                assert f'K ({fmt})' in logline and f'V ({fmt})' in logline, logline
                print('KV actual:', fmt, flush=True)
            cmd('ai set flash off', 'exige Flash Attention', False)
            cmd('ai set backend vulkan', 'Retour aux réglages', False)
            cmd('api test Once', 'tokens: 8')
            cmd('ai profile', '"parallel": 2')
            cmd('ai stop')
        if phase == 'profile-reboot':
            cmd('api test Once', 'tokens: 8')
            cmd('ai profile', '"kv-v": "q4_0"')
            cmd('ai reset', 'context=512 x 1')
            cmd('api test Once', 'tokens: 8')
            cmd('ai stop')
        if phase == 'default':
            cmd('ram swap 0 60', '1–256', False)
            cmd('ram swap 256 60', 'insuffisant', False)
            cmd(fault + 'changed-disk', 'REFUSED_WRONG_DISK')
            cmd('swapoff /data/.aios-swap')
            cmd(fault + 'failed-allocation', 'OLD_SWAP_OK')
            cmd(fault + 'failed-mkswap', 'OLD_SWAP_OK')
            cmd('sync')
            # Cut power only to this disposable guest while the new file is staged.
            vm.sendline((fault + 'interrupt').encode())
            vm.expect_exact(b'STAGING_BEFORE_MKSWAP', timeout=60)
            vm.kill(9)
            vm.expect(pexpect.EOF, timeout=30)
            print('Cut power: staging, before mkswap', flush=True)
            return
        if phase == 'recovered':
            cmd('blkid -p -s LABEL -o value /data/.aios-swap', 'IAOS_SWAP')
            cmd('test ! -e /data/.aios-swap.next')
            # Drive the actual French dialog, not just the CLI it wraps.
            vm.sendline(b'os')
            for label, keys in [('Choisissez', b'+\r'), ('aille et', b'\r'),
                                ('Taille en Gio', b'2\r'), ('Swappiness', b'35\r'),
                                ('complément du swap', b'+\r'), ('Appliquer au', b'\r'),
                                ('pour revenir au menu', b'\r'), ('Choisissez', b'\x1b')]:
                vm.expect_exact(label.encode(), timeout=20)
                vm.send(keys)
            vm.expect_exact(b'# ', timeout=15)
            cmd('ram swap', '2 GiB | swappiness 35 | zram on')
            print('Menu: 2 GiB / 35 / zram on', flush=True)
            cmd('model disk /dev/vdd1', 'model list', answer='oui')
            cmd('model list', 'disk:fixture.gguf')
            cmd('touch /run/nodia/library/no', success=False)
            cmd('model use disk:fixture.gguf', 'HTTP OK | cpu')
            cmd('api test Once', 'tokens: 8')
            cmd('grep -F fixture.gguf /proc/$(pidof llama-server)/maps', '/run/nodia/library/fixture.gguf')
            cmd('ai stop')
            cmd('mkswap /dev/vdb >/dev/null && swapon /dev/vdb')
            assert '/dev/vdb' not in cmd('install-os list')
            cmd('swapoff /dev/vdb')
        if phase == 'resized':
            cmd('cat /proc/swaps', '/dev/zram0')
            cmd('model list', 'disk:fixture.gguf')
            cmd('api test Once', 'tokens: 8')
            cmd('test ! -e /data/.aios-swap.next')
            cmd('test "$(pidof llama-server)" = "$(cat /sys/fs/cgroup/nodia/cgroup.procs)"')
            remote = pexpect.spawn('ssh', ['-T', *ssh_args(root), 'sh'], timeout=30, echo=False)
            remote.logfile_read = log
            try:
                remote.sendline(b'printf "avant:%s:%s\\n" "$(id -un)" "$$"')
                remote.expect(rb'avant:aios:([0-9]+)\r?\n')
                shell_pid = remote.match[1]
                cmd('echo 0 >/sys/fs/cgroup/nodia/memory.swap.max')
                cmd('echo 1048576 >/sys/fs/cgroup/nodia/memory.max')
                cmd('cat /sys/fs/cgroup/nodia/memory.events', 'oom_group_kill 1')
                cmd('grep -q "^populated 0" /sys/fs/cgroup/nodia/cgroup.events')
                remote.sendline(b'printf "apres:%s:%s\\n" "$(id -un)" "$$"; exit 0')
                remote.expect(rb'apres:aios:' + shell_pid + rb'\r?\n')
                remote.expect(pexpect.EOF)
                remote.close()
                assert remote.exitstatus == 0 and remote.signalstatus is None
                print('llama-server OOM: SSH remote PID', shell_pid.decode(), 'unchanged, rc=0', flush=True)
            finally:
                remote.close(force=True)
            cmd('ai status', 'Serveur au repos')
            cmd('model disk off')
            cmd('test ! -e /run/nodia/library/fixture.gguf')
            cmd('python3 -I -c \'import sys;sys.path.insert(0,"/usr/lib/nodia");import engine;engine.prepare(128)\'')
            cmd('cat /sys/fs/cgroup/nodia/memory.swap.max', '2147483648')
            cmd('test $(cat /sys/fs/cgroup/nodia/memory.high) -lt 134217728')
            # Exercise the same cgroup with a disposable anonymous allocator.
            cmd('sh -c \'echo $$ >/sys/fs/cgroup/nodia/cgroup.procs; exec python3 -c "a=bytearray(160*1024**2)"\'')
            cmd('test $(cat /sys/fs/cgroup/nodia/memory.swap.peak) -gt 0')
            cmd('echo 0 >/sys/fs/cgroup/nodia/memory.swap.max')
            cmd('sh -c \'echo $$ >/sys/fs/cgroup/nodia/cgroup.procs; exec python3 -c "a=bytearray(192*1024**2)"\'', success=False)
            # A group OOM may count multiple tasks. Verify a single group event.
            cmd('cat /sys/fs/cgroup/nodia/memory.events', 'oom_group_kill 2')
            cmd('grep -q "^populated 0" /sys/fs/cgroup/nodia/cgroup.events')
            ssh(root)
        vm.sendline(b'sync; poweroff -f')
        vm.expect(pexpect.EOF, timeout=45)
        print('PASS:', phase, flush=True)
    finally:
        vm.close(force=True)


name = 'profiles' if PROFILES else 'memory'
with tempfile.TemporaryDirectory(dir='work') as folder, open(f'logs/{name}-qemu.log', 'wb') as log:
    root = Path(folder).resolve()
    fixture(root)
    for path in [BASE / 'vmlinuz', BASE / 'rootfs.squashfs', root / 'fixture.gz']:
        with path.open('rb') as f:
            log.write(f'{path.name} {hashlib.file_digest(f, "sha256").hexdigest()}\n'.encode())
    table = disk(root / 'system', 24, [('BIOS_BOOT', 2), ('ESP', 128), ('SYS_A', 600),
                                      ('SYS_B', 600), ('CFG', 256), ('DATA', 0)])
    disk(root / 'blank', 24, [])
    replacement = disk(root / 'small', 23, [('WRONG', 128)])
    extra = disk(root / 'library', 1, [('LIBRARY', 0)])
    for subdir in ['slot/boot', 'cfg/ssh', 'data', 'models']:
        (root / subdir).mkdir(parents=True)
    shutil.copyfile(BASE / 'rootfs.squashfs', root / 'slot/boot/rootfs.squashfs')
    run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', root / 'id')
    shutil.copyfile(root / 'id.pub', root / 'cfg/test.pub')
    create(root / 'models/fixture.gguf')
    for part, source in [('SYS_A', 'slot'), ('CFG', 'cfg'), ('DATA', 'data')]:
        ext4(root / 'system', table[part], root / source)
    ext4(root / 'library', extra['LIBRARY'], root / 'models')
    ext4(root / 'small', replacement['WRONG'], root / 'data')
    phases = ('profiles', 'profile-reboot') if PROFILES else ('default', 'recovered', 'resized', 'live')
    for phase in phases:
        boot(root, table, phase, log)
