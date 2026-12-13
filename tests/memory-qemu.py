"""Offline M1-M8 integration fixture, not a bootloader or release-image test.

Boot the existing Buildroot kernel and SquashFS directly, binding the current
memory/storage scripts over that read-only system from a temporary initramfs.
Only generated regular files are attached to QEMU. No loop devices or sudo.
"""
import gzip
import hashlib
import http.client
import json
import os
import re
import secrets
import socket
import ssl
import time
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
VK_PLUGIN = os.getenv('QA_VK_PLUGIN') if PROFILES else None
ACCESS = sys.argv[1:] == ['--access']
SUDO_TARGET = os.getenv('QA_SUDO_TARGET') if ACCESS else None
NETWORK = sys.argv[1:] == ['--network']
NET_TARGET = os.getenv('QA_NET_TARGET') if NETWORK else None
KERNEL = Path(os.environ['QA_NET_KERNEL']) if NET_TARGET else BASE / 'vmlinuz'
API = sys.argv[1:] == ['--api']
SDK = sys.argv[1:] == ['--sdk']
if SDK:
    PORT = 2291
if NETWORK:
    PORT = 2288
elif PROFILES:
    PORT = 2289
elif API:
    PORT = 2290
if sys.argv[1:] and not (ACCESS or PROFILES or NETWORK or API or SDK):
    sys.exit('usage: memory-qemu.py [--access|--network|--profiles|--api|--sdk]')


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


def initramfs_payload(image):
    """Skip mk-initramfs.sh's optional, uncompressed newc microcode archive."""
    offset = 0
    while image.startswith(b'070701', offset):
        header = image[offset:offset + 110]
        size = int(header[54:62], 16)
        length = int(header[94:102], 16)
        name = image[offset + 110:offset + 110 + length]
        offset = (offset + 110 + length + 3) & ~3
        offset = (offset + size + 3) & ~3
        if name == b'TRAILER!!!\0':
            offset = (offset + 511) & ~511
            break
    return gzip.decompress(image[offset:])


def fixture(root):
    init = root / 'initfs'
    init.mkdir()
    run('cpio', '-id', '--quiet', '--no-absolute-filenames', cwd=init,
        input=initramfs_payload((BASE / 'initramfs.cpio.gz').read_bytes()))
    script = init / 'init'
    marker = 'for dir in proc sys dev run; do'
    assert script.read_text().count(marker) == 1
    mounts = ['/usr/lib/nodia', '/etc/init.d', '/usr/bin/nodia', '/usr/sbin/aios-setup']
    qa = init / 'qa'
    shutil.copytree('output-cpu/target/etc/init.d', qa / 'etc/init.d', symlinks=True)
    shutil.copytree(OVERLAY / 'etc/init.d', qa / 'etc/init.d', dirs_exist_ok=True)
    shutil.copytree(OVERLAY / 'usr/lib/nodia', qa / 'usr/lib/nodia', ignore=shutil.ignore_patterns('__pycache__'))
    (qa / 'etc/aios').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OVERLAY / 'etc/aios/models.json', qa / 'etc/aios/models.json')
    mounts.append('/etc/aios/models.json')
    # This old kernel lacks NF_TABLES. Never treat this as a firewall test.
    if NET_TARGET:
        shutil.copy2(Path(NET_TARGET) / 'etc/init.d/S35nftables', qa / 'etc/init.d')
        (qa / 'etc/hosts').write_text('127.0.0.1 localhost connectivitycheck.gstatic.com\n')
        mounts.append('/etc/hosts')
    else:
        with (qa / 'usr/lib/nodia/sharing.py').open('a') as f:
            f.write('\ndef check_firewall(): pass\ndef firewall(port=None): pass\n')
    if PROFILES:
        shutil.copyfile('tests/parallel_requests.py', qa / 'usr/lib/nodia/parallel_requests.py')
        shutil.copyfile('tests/tools_request.py', qa / 'usr/lib/nodia/tools_request.py')
        if VK_PLUGIN:
            engine = qa / 'usr/lib/nodia/engine.py'
            engine.write_text(engine.read_text().replace(
                'env = dict(PATH=', 'env = dict(GGML_BACKEND_PATH="/run/aios-slot/boot/libggml-vulkan.so", PATH='))
        # llama.cpp maps allocator details to level 4 (trace). Keep that
        # verbosity confined to this synthetic guest, never user prompts.
        with (qa / 'usr/lib/nodia/profiles.py').open('a') as f:
            f.write('\n_base_options = options\ndef options(values, *, server):\n'
                    '    return _base_options(values, server=server) + ["--verbosity", "4"]\n')
    shutil.copyfile('tests/memory_faults.py', qa / 'usr/lib/nodia/memory_faults.py')
    if ACCESS:
        shutil.copyfile('tests/access_faults.py', qa / 'usr/lib/nodia/access_faults.py')
    for name, src in zip(mounts[2:], [OVERLAY / 'usr/bin/nodia', 'package/aios-installer/files/aios-setup']):
        dest = qa / name[1:]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    # Recreate the accounts as Buildroot does at fakeroot time, independently
    # of the old CPU filesystem. No host accounts or private keys involved.
    for file in ('passwd', 'group', 'shadow'):
        shutil.copyfile('output-cpu/target/etc/' + file, qa / 'etc' / file)
    shadow = qa / 'etc/shadow'
    shadow.write_text('\n'.join(('root:*:' + s.split(':', 2)[2]) if s.startswith('root:') else s
                                for s in shadow.read_text().splitlines()) + '\n')
    shadow.chmod(0o600)
    table = root / 'users'
    rows = Path('output-cpu/build/buildroot-fs/full_users_table.txt').read_text().split('# Utilisateur dédié')[0]
    table.write_text(rows + '\n' + Path('board/aios/users.txt').read_text())
    run('buildroot/support/scripts/mkusers', table, qa,
        env=dict(os.environ, BR2_CONFIG='output-cpu/.config'), stdout=subprocess.DEVNULL)
    shutil.copytree(OVERLAY / 'etc/ssh', qa / 'etc/ssh')
    if API:
        shutil.copyfile('tests/api_checks.py', qa / 'usr/lib/nodia/api_checks.py')
    if API and 'QA_OPENSSL' in os.environ:
        shutil.copy2(os.environ['QA_OPENSSL'], qa / 'openssl')
        script_api = qa / 'usr/lib/nodia/sharing.py'
        script_api.write_text(script_api.read_text().replace("'/usr/bin/openssl'", "'/run/qa/openssl'")
                              .replace("run('openssl',", "run('/run/qa/openssl',"))
    if NETWORK:
        shutil.copyfile('tests/wifi_profiles.py', qa / 'usr/lib/nodia/wifi_profiles.py')
        # Old SquashFS has no tzdata. Exercise two real TZif files with the
        # same region symlinks as Buildroot, under the injected runtime tree.
        for zone in (() if NET_TARGET else ('Etc/UTC', 'Europe/Paris')):
            region = zone.split('/')[0]
            dest = qa / 'zones/posix' / zone
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path('/usr/share/zoneinfo') / zone, dest)
            (qa / 'zones' / region).symlink_to('posix/' + region)
        for script_zone in (() if NET_TARGET else (qa / 'etc/init.d/S01persist', qa / 'usr/lib/nodia/network.py')):
            script_zone.write_text(script_zone.read_text().replace('/usr/share/zoneinfo', '/run/qa/zones'))
        if 'QA_WPA' in os.environ:
            shutil.copy2(os.environ['QA_WPA'], qa / 'usr/sbin/wpa_supplicant')
            mounts.append('/usr/sbin/wpa_supplicant')
    mounts.extend(['/etc/passwd', '/etc/group', '/etc/shadow', '/etc/ssh/sshd_config', '/home'])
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
                 '-i', str(root / 'id'), '-p', str(PORT), 'admin@127.0.0.1']


def sudo_checks(root, password, log):
    remote = pexpect.spawn('ssh', ['-tt', *ssh_args(root), 'TERM=vt100 sh -i'],
                           timeout=45, echo=False)
    try:
        remote.sendline(b"sudo -p 'QA-%p: ' id -u")
        remote.expect_exact(b'QA-admin: ')
        remote.sendline(secrets.token_hex(14).encode())
        remote.expect_exact(b'QA-admin: ')
        log.write(b'SUDO_QA: wrong password prompted again\n')
        remote.sendline(password)
        remote.expect(rb'\r?\n0\r?\n')
        assert password not in remote.before
        remote.sendline(b"sudo -n id -u; echo NO_CACHE=$?")
        remote.expect_exact(b'NO_CACHE=1')
        log.write(b'SUDO_QA: authenticated UID=0, subsequent sudo -n exit=1\n')
        remote.sendline(b"sudo -p 'QA-%p: ' os")
        remote.expect_exact(b'QA-admin: ')
        remote.sendline(password)
        remote.expect_exact(b'Choisissez une rubrique')
        assert password not in remote.before
        remote.send(b'\x1b')
        remote.expect_exact(b'$ ')
        remote.sendline(b'os')
        remote.expect_exact(b'Choisissez une rubrique')
        remote.send(b'++++++\r')
        remote.expect_exact('Mot de passe réservé'.encode())
        remote.send(b'++++++++\r')
        remote.expect_exact([b'Password: ', b'password for admin:'])
        remote.sendline(password)
        remote.expect_exact(b'Choisissez une rubrique')
        assert password not in remote.before
        remote.send(b'\x1b')
        remote.expect_exact(b'pour revenir au menu')
        remote.sendline()
        remote.expect_exact('Mot de passe réservé'.encode())
        remote.send(b'\x1b')
        remote.expect_exact(b'Choisissez une rubrique')
        remote.send(b'\x1b')
        remote.expect_exact(b'$ ')
        remote.sendline(b'id -un')
        remote.expect(rb'(?m)^admin\r?\n')
        log.write(b'SUDO_QA: sudo os and interactive elevation opened; returned to admin\n')
        print('SSH sudo: wrong password rejected, UID 0, no cache, os menu, back to admin', flush=True)
    finally:
        remote.close(force=True)


def ssh(root):
    result = run('ssh', *ssh_args(root), 'id -un', stdout=subprocess.PIPE)
    assert result.stdout.strip() == b'admin'
    print('SSH admin OK', flush=True)


def ssh_closed(root):
    result = subprocess.run(['ssh', *ssh_args(root), 'id -un'], capture_output=True, timeout=20)
    assert result.returncode == 255 and b'Permission denied' not in result.stderr, result.stderr
    print('New SSH connection blocked:', result.stderr.decode().splitlines()[0], flush=True)


def isolate_network():
    # Enter after fakeroot has restored the image's multiple UIDs.
    import ctypes
    uid, gid = os.getuid(), os.getgid()
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.unshare(0x10000000 | 0x40000000):  # CLONE_NEWUSER | CLONE_NEWNET
        raise OSError(ctypes.get_errno(), 'unshare user/network')
    Path('/proc/self/setgroups').write_text('deny')
    Path('/proc/self/uid_map').write_text(f'0 {uid} 1\n')
    Path('/proc/self/gid_map').write_text(f'0 {gid} 1\n')
    if socket.if_nameindex() != [(1, 'lo')]:
        sys.exit('Unexpected network interface in test namespace')
    run('ip', 'link', 'set', 'lo', 'up')


def boot(root, table, phase, log, password):
    # Restricted slirp omits the gateway and DNS options in DHCP replies.
    # Only allow normal DHCP inside a dedicated loopback-only namespace.
    restrict = 'on'
    if NET_TARGET:
        if socket.if_nameindex() != [(1, 'lo')]:
            sys.exit('QA_NET_TARGET requires an isolated loopback-only network namespace')
        restrict = 'off'
    args = ['-accel', 'tcg', '-cpu', 'qemu64', '-m', '4096', '-smp', '2', '-machine', 'q35',
            '-display', 'none', '-serial', 'stdio', '-no-reboot', '-kernel', str(KERNEL),
            '-initrd', str(root / 'fixture.gz'), '-netdev', f'user,id=n,restrict={restrict},hostfwd=tcp:127.0.0.1:{PORT}-:22',
            '-device', 'virtio-net-pci,netdev=n']
    if phase == 'network-fallback':
        args.extend(['-S', '-qmp', f'unix:{root}/qmp,server=on,wait=off'])
    if API:
        args[args.index('-netdev') + 1] += ',hostfwd=tcp:127.0.0.1:18092-:8080'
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

    def await_event(fragment):
        # Match the event in the guest, not the echoed console command.
        cmd('python3 -I -c \'import time,pathlib; p=pathlib.Path("/run/nodia/last-event"); '
            f'assert any((p.is_file() and "{fragment}" in p.read_text()) or time.sleep(.25) '
            'for _ in range(160));print(p.read_text())\'')

    def check_closed():
        cmd('python3 -I -c \'from pathlib import Path; '
            'assert not any(r.split()[1].endswith(":0016") and r.split()[3]=="0A" '
            'for f in Path("/proc/net").glob("tcp*") for r in f.read_text().splitlines()[1:])\'')
        ssh_closed(root)

    fault = 'python3 -I /usr/lib/nodia/memory_faults.py '

    try:
        print('Boot:', phase, flush=True)
        if phase == 'network-fallback':
            monitor = socket.socket(socket.AF_UNIX)
            monitor.settimeout(10)
            for attempt in range(100):
                try:
                    monitor.connect(str(root / 'qmp'))
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    if attempt == 99:
                        raise
                    time.sleep(.05)
            stream = monitor.makefile('rb')
            assert 'QMP' in json.loads(stream.readline())

            def qmp(command, **params):
                monitor.sendall((json.dumps(dict(execute=command, arguments=params)) + '\n').encode())
                while True:
                    reply = json.loads(stream.readline())
                    if 'event' not in reply:
                        assert 'return' in reply, reply
                        return

            qmp('qmp_capabilities')
            qmp('set_link', name='n', up=False)
            qmp('cont')
        if vm.expect([b'Guide local', b'recovery shell', b'Kernel panic']):
            raise RuntimeError(vm.before[-700:])
        vm.expect_exact(b'# ')
        if phase == 'network-fallback':
            cmd('test "$(cat /sys/class/net/enx525400123456/carrier)" = 0')
            cmd('test -z "$(ip -4 -o addr show dev enx525400123456)"')
            cmd('test -n "$(pidof udhcpc)"')
            qmp('set_link', name='n', up=True)
            stream.close()
            monitor.close()
            cmd('i=0; until ip -4 addr show dev enx525400123456 | grep -q 10.0.2.15; do '
                'i=$((i+1)); [ "$i" -lt 60 ] || break; sleep 1; done; test "$i" -lt 60')
            print('Late cable: link down at console, DHCP lease after link up', flush=True)
        if phase == 'live':
            cmd('test $(wc -l </proc/swaps) -eq 1')
            cmd('ram swap 1 50', 'installation', False)
        else:
            gib = 2 if phase == 'resized' else 16
            cmd('cat /proc/swaps', '/data/.aios-swap')
            cmd('python3 -I -c \'import os;s=os.stat("/data/.aios-swap");print(s.st_size,oct(s.st_mode&511))\'',
                f'{gib * 1024 * MIB} 0o600')
            cmd('cat /proc/sys/vm/swappiness', '60' if gib == 16 else '35')
            if phase == 'access':
                cmd('test ! -s /run/sshd.pid')
                check_closed()
                vm.sendline(b'os')
                for label, keys in [('Choisissez', b'++++++\r'), ('Mot de passe réservé', b'++\r'),
                                    ('Chemin de la clé publique', b'/cfg/test.pub\r'),
                                    ('pour revenir au menu', b'\r'), ('Mot de passe réservé', b'+\r')]:
                    vm.expect_exact(label.encode(), timeout=25)
                    vm.send(keys)
                vm.expect_exact('12 caractères minimum'.encode(), timeout=25)
                vm.logfile_read = None
                try:
                    vm.sendline(password)
                    vm.expect_exact(b'Confirmer : ', timeout=15)
                    assert password not in vm.before
                    vm.sendline(password)
                    vm.expect_exact(b'pour revenir au menu', timeout=35)
                    assert password not in vm.before and b'Mot de passe admin' in vm.before, 'Password setup failed'
                finally:
                    vm.logfile_read = log
                vm.sendline()
                vm.expect_exact('Mot de passe réservé'.encode(), timeout=15)
                vm.send(b'\x1b')
                vm.expect_exact(b'Choisissez', timeout=15)
                vm.send(b'\x1b')
                vm.expect_exact(b'# ', timeout=15)
                print('SSH menu import + masked password OK', flush=True)
            if phase == 'access-disabled':
                cmd('test -f /cfg/ssh/disabled && test ! -e /run/sshd.pid')
                check_closed()
                cmd('sshctl start')
            if phase in ('default', 'profiles', 'network', 'api', 'sdk'):
                cmd('sshctl import /cfg/test.pub')
            ssh(root)
            if API:
                if phase == 'api':
                    cmd('model disk /dev/vdd1', 'model list', answer='oui')
                    cmd('model use disk:fixture.gguf', 'HTTP OK')
                    vm.sendline(b'os')
                    for label, keys in [('Choisissez', b'\r'), ('Modèles et serveur', b'+' * 19 + b'\r'),
                                        ('Local par défaut', b'+\r'), ('10.0.2.15', b'\r'),
                                        ('IPv4 du serveur', b'10.0.2.15\r'), ('[oui/non]', b'oui\r'),
                                        ('pour revenir au menu', b'\r'), ('Local par défaut', b'+' * 10 + b'\r'),
                                        ('Interface web :', b'\r'), ('Local par défaut', b'\x1b'),
                                        ('Modèles et serveur', b'\x1b'), ('Choisissez', b'\x1b')]:
                        vm.expect_exact(label.encode(), timeout=45)
                        if label == 'pour revenir au menu':
                            assert b'HTTP OK' in vm.before, vm.before[-450:]
                        vm.send(keys)
                    vm.expect_exact(b'# ')
                    cmd('api key add', 'HTTP OK')
                cmd('api status', 'https://127.0.0.1')
                cmd('test ! -e /etc/init.d/S89gateway && test ! -e /usr/lib/nodia/gateway.py')
                cmd('api certificate', 'Fingerprint')
                cmd('api test Once', 'tokens: 8')
                context = ssl.create_default_context(cadata=subprocess.check_output(
                    ['ssh', *ssh_args(root), 'cat /cfg/aios/api.crt'], text=True))

                def request(token, expected):
                    client = http.client.HTTPSConnection('127.0.0.1', 18092, context=context, timeout=15)
                    try:
                        client.request('GET', '/v1/models', headers={'Authorization': 'Bearer ' + token})
                        response = client.getresponse()
                        response.read()
                        assert response.status == expected, (response.status, expected)
                    finally:
                        client.close()

                if phase != 'api-rotated':
                    cmd('python3 -I /usr/lib/nodia/api_checks.py', 'HTTPS_KEYS_OK')
                if phase == 'api':
                    vm.logfile_read = None
                    try:
                        vm.sendline(b'cat /cfg/aios/api.key')
                        for _ in range(2):
                            vm.expect(rb'([a-f0-9]{64})\r')
                            previous_keys.append(vm.match[1].decode())
                        vm.expect_exact(b'# ')
                    finally:
                        vm.logfile_read = log
                    assert len(set(previous_keys)) == 2
                for token in previous_keys:
                    request(token, 401 if phase == 'api-rotated' else 200)
                if phase == 'api-reboot':
                    cmd('api key remove ' + hashlib.sha256(previous_keys[1].encode()).hexdigest()[:16], 'HTTP OK')
                    request(previous_keys[1], 401)
                    request(previous_keys[0], 200)
                    cmd('api key new', 'HTTP OK', answer='oui')
                    cmd('test "$(wc -l </cfg/aios/api.key)" = 1')
                    for token in previous_keys:
                        request(token, 401)
                    print('Single revocation and rotation: previous keys refused', flush=True)
                if phase == 'api-rotated':
                    vm.logfile_read = None
                    try:
                        vm.sendline(b'cat /cfg/aios/api.key')
                        vm.expect(rb'([a-f0-9]{64})\r')
                        active_key = vm.match[1].decode()
                        vm.expect_exact(b'# ')
                    finally:
                        vm.logfile_read = log
                    request(active_key, 200)
                    print('Post-reboot 200 for replacement key', flush=True)
                    print('Post-reboot 401 for both revoked keys', flush=True)
                    cmd('api local', 'localhost')
                    cmd('test ! -e /run/nodia/api.pem && test ! -e /run/nodia/lan.key')
                    cmd('api test Once', 'tokens: 8')
                else:
                    print('HTTPS with verified certificate and two distinct keys OK', flush=True)
            if NET_TARGET:
                cmd('net check-firewall')
                cmd('net firewall', 'policy drop')
                cmd('net zones | grep -x Europe/Paris')
                if phase == 'network':
                    cmd('net route', 'default via 10.0.2.2')
                    cmd('net dns', 'nameserver 10.0.2.3')
                    cmd('nft delete table inet iaos')
                    cmd('/etc/init.d/S40network start', 'network disabled', False)
                    cmd('/etc/init.d/S35nftables start', 'OK')
                    cmd('net check-firewall')
                    cmd('mkdir -p /run/web/generate_204 && echo QA_PORTAL_OK >/run/web/generate_204/index.html')
                    cmd('python3 -m http.server 80 -b 127.0.0.1 -d /run/web >/run/http.log 2>&1 & echo $! >/run/http.pid')
                    vm.sendline(b'os')
                    for label, keys in [('Choisissez', b'+++++\r'), ('profils Wi-Fi', b'+'*18+b'\r'),
                                        ('policy drop', b'\r'), ('profils Wi-Fi', b'+'*13+b'\r'),
                                        ('[oui/non]', b'oui\r'), ('QA_PORTAL_OK', b'\rQ'),
                                        ('pour revenir au menu', b'\r'), ('profils Wi-Fi', b'\x1b'),
                                        ('Choisissez', b'\x1b')]:
                        vm.expect_exact(label.encode(), timeout=40)
                        if label == 'QA_PORTAL_OK':
                            run('ssh', *ssh_args(root),
                                '''grep "^Uid:" /proc/$(pidof links | cut -d' ' -f1)/status | grep -w 65534''')
                        vm.send(keys)
                    vm.expect_exact(b'# ')
                    cmd('kill "$(cat /run/http.pid)"')
                    # SimpleHTTPRequestHandler redirects directory URLs to a trailing slash.
                    cmd("grep -E 'GET /generate_204 HTTP/[^ ]+\" 301' /run/http.log")
                    cmd("grep -E 'GET /generate_204/ HTTP/[^ ]+\" 200' /run/http.log")
                    print('DHCP, nftables menu and local Links portal OK', flush=True)
            if phase == 'network-fallback':
                cmd('net status', '10.0.2.15/24')
                cmd('test -n "$(pidof udhcpc)"')
                cmd('grep -F "trying wired DHCP" /run/boot.log')
                ssh(root)
                cmd('net dhcp enx525400123456', 'Configuration enregistrée')
                cmd('test ! -e /run/aios-network-fallback')
                ssh(root)
            elif NETWORK:
                if phase == 'network':
                    cmd('model rate', 'illimité')
                    vm.sendline(b'os')
                    for label, keys in [('Choisissez', b'\r'), ('Modèles et serveur', b'+'*20+b'\r'),
                                        ('Nouvelle limite', b'512\r'), ('512 Kio/s', b''),
                                        ('pour revenir au menu', b'\r'), ('Modèles et serveur', b'\x1b'),
                                        ('Choisissez', b'\x1b')]:
                        vm.expect_exact(label.encode(), timeout=30)
                        if keys:
                            vm.send(keys)
                    vm.expect_exact(b'# ')
                    cmd('model rate -1', '1048576', False)
                    cmd("""python3 -I -c 'import fcntl,subprocess
lock=open("/run/nodia/control.lock","a")
fcntl.flock(lock,fcntl.LOCK_EX)
assert "512 Kio/s" in subprocess.check_output(["model","rate"],text=True)
assert subprocess.run(["model","rate","128"]).returncode != 0'""")
                    cmd('aide model', '512 Kio/s')
                    cmd('aide --en model', '512 KiB/s')
                    cmd('net hostname BAD_NAME', 'minuscules', False)
                    cmd('net static enx525400123456 10.0.2.15/24 192.168.3.1 10.0.2.3', 'passerelle', False)
                    ssh(root)
                    vm.sendline(b'os')
                    for label, keys in [('Choisissez', b'+++++\r'), ('profils Wi-Fi', b'++\r'),
                                        ('Interface filaire', b'\r'), ('IPv4/CIDR', b'10.0.2.15/24\r'),
                                        ('Passerelle', b'10.0.2.2\r'), ('DNS', b'10.0.2.3\r'),
                                        ('pour revenir au menu', b'\r'), ('profils Wi-Fi', b'++++++++++++\r'),
                                        ('minuscules', b'nodia-qa\r'), ('pour revenir au menu', b'\r'),
                                        ('profils Wi-Fi', b'+++++++\r'), ('SSID', b'QA Guest\r'),
                                        ('Réseau caché', b'\r'), ('pour revenir au menu', b'\r'),
                                        ('profils Wi-Fi', b'+' * 19 + b'\r'),
                                        ('Choisir le fuseau horaire', b'\r' if NET_TARGET else b'+\r'), ('pour revenir au menu', b'\r'),
                                        ('profils Wi-Fi', b'\x1b'), ('Choisissez', b'\x1b')]:
                        vm.expect_exact(label.encode(), timeout=30)
                        vm.send(keys)
                    vm.expect_exact(b'# ')
                    if NET_TARGET:
                        cmd('net timezone', 'Africa/Abidjan')
                        cmd('net timezone Europe/Paris')
                    cmd('wifi country FR')
                    cmd('wifi priority "QA Guest" 23')
                    cmd('python3 -I /usr/lib/nodia/wifi_profiles.py', 'WPA_CONFIG_OK')
                    cmd('net timezone ../etc/passwd', 'Fuseau horaire inconnu', False)
                cmd('net timezone', 'Europe/Paris')
                if NET_TARGET:
                    cmd('unset TZ; date +%Z | grep -Ex "CEST|CET"')
                cmd('TZ=:/run/localtime date +%Z | grep -Ex "CEST|CET"')
                cmd('hostname', 'nodia-qa')
                cmd('wifi list', 'QA Guest')
                cmd('net status', '10.0.2.15/24')
                cmd('net route', 'default via 10.0.2.2')
                cmd('net dns', 'nameserver 10.0.2.3')
                cmd('test -z "$(pidof udhcpc)"')
                ssh(root)
                if phase == 'network-reboot':
                    cmd('model --en rate', '512 KiB/s')
                    cmd('model rate 0', 'illimité')
                    print('Model download limit: menu, invalid input, FR/EN, persistence and reset OK', flush=True)
                    cmd('wifi forget "QA Guest"')
                    assert 'QA Guest' not in cmd('wifi list')
                    cmd('net dhcp enx525400123456', 'Configuration enregistrée')
                    cmd('net status', '10.0.2.15/24')
                    cmd('test -n "$(pidof udhcpc)"')
                    ssh(root)
                    cmd('echo invalid >/cfg/aios/network.json')
                    cmd('printf "MODE=static\\nIFACE=absent0\\nADDRESS=192.168.8.3/24\\n" >/cfg/aios/network.conf')
            if phase.startswith('access'):
                vm.sendline(b'python3 -I /usr/lib/nodia/access_faults.py ' +
                            (b'inject' if phase == 'access' else b'') + b'; echo __access=$?')
                vm.expect_exact(b'Verify: ', timeout=20)
                vm.logfile_read = None
                try:
                    vm.sendline(password)
                    vm.expect(rb'__access=(\d+)\r', timeout=100)
                    assert password not in vm.before
                    log.write(vm.before)
                    assert vm.match[1] == b'0' and b'LIBCRYPT_OK' in vm.before, vm.before[-500:]
                finally:
                    vm.logfile_read = log
                vm.expect_exact(b'# ')
                print('Target libcrypt: admin password verified', flush=True)
                effective = cmd('/usr/sbin/sshd -T').lower().splitlines()
                for setting in ('authenticationmethods publickey', 'permitrootlogin no',
                                'passwordauthentication no', 'kbdinteractiveauthentication no',
                                'allowusers admin', 'authorizedkeysfile /cfg/ssh/admin_authorized_keys'):
                    assert setting in effective, (setting, effective)
                cmd('python3 -I -c \'from pathlib import Path; s=Path("/etc/shadow"); '
                    'h=Path("/cfg/aios/admin.hash"); assert s.samefile("/run/aios-shadow"); '
                    'assert not (h.stat().st_mode & 0o077 or s.stat().st_mode & 0o077); '
                    'p=dict(line.split(":")[:2] for line in s.read_text().splitlines()); '
                    'assert p["root"]=="*" and p["admin"]==h.read_text().strip() and p["admin"].startswith("$y$")\'')
                cmd('grep -q "^aios:.*:/usr/sbin/nologin$" /etc/passwd')
                for user, flags in [('root', []), ('aios', []), ('admin', ['-oPubkeyAuthentication=no']),
                                    ('admin', ['-oIdentityAgent=none', '-i', str(root / 'legacy')])]:
                    args = ssh_args(root)[:-1]
                    if '-i' in flags:
                        del args[args.index('-i'):args.index('-i') + 2]
                    args += [*flags, user + '@127.0.0.1', 'id -un']
                    denied = subprocess.run(['ssh', *args], capture_output=True)
                    assert denied.returncode == 255 and b'Permission denied (publickey)' in denied.stderr, denied.stderr
                print('root, aios, no key and legacy key refused; admin hash mounted', flush=True)
                if phase == 'access-reboot':
                    if SUDO_TARGET:
                        for file, mode in [('/usr/bin/sudo', '0o4755'), ('/etc/sudoers', '0o440')]:
                            cmd(f'python3 -I -c \'import os;s=os.stat("{file}");'
                                'print(s.st_uid,s.st_gid,oct(s.st_mode&4095))\'', '0 0 ' + mode)
                        for file in ('usr/bin/sudo', 'usr/libexec/sudo/sudoers.so'):
                            digest = hashlib.sha256((Path(SUDO_TARGET) / file).read_bytes()).hexdigest()
                            cmd(f'python3 -I -c \'import hashlib;print(hashlib.file_digest('
                                f'open("/{file}","rb"),"sha256").hexdigest())\'', digest)
                        cmd('visudo -c', 'parsed OK')
                        cmd('sudo -l -U aios', 'User aios is not allowed to run sudo')
                        cmd('sudo -l -U aios /usr/bin/id -u', success=False)
                        cmd('sudo -u aios sudo -n id -u', success=False)
                        sudo_checks(root, password, log)
                    cmd('sshctl restart')
                    ssh(root)
                    remote = pexpect.spawn('ssh', ['-T', *ssh_args(root), 'sh'], timeout=30, echo=False)
                    remote.logfile_read = log
                    try:
                        remote.sendline(b'printf "before:%s:%s\\n" "$(id -un)" "$$"')
                        remote.expect(rb'before:admin:([0-9]+)\r?\n')
                        shell = remote.match[1]
                        vm.sendline(b'menu --en')
                        for label, keys in [(b'Choose a section', b'++++++\r'), (b'Password for sudo', b'++++++\r'),
                                            (b'Press Enter to return', b'\r'), (b'Password for sudo', b'\x1b'),
                                            (b'Choose a section', b'\x1b')]:
                            vm.expect_exact(label, timeout=20)
                            vm.send(keys)
                        vm.expect_exact(b'# ')
                        check_closed()
                        remote.sendline(b'printf "after:%s:%s\\n" "$(id -un)" "$$"; exit 0')
                        remote.expect(rb'after:admin:' + shell + rb'\r?\n')
                        remote.expect(pexpect.EOF)
                        remote.close()
                        assert remote.exitstatus == 0
                    finally:
                        remote.close(force=True)
                    print('English SSH menu: stopped new connections, existing shell preserved', flush=True)
                    cmd('test ! -e /run/sshd.pid')
        listed = cmd('install-os list', '/dev/vdb')
        assert '/dev/vda' not in listed and '/dev/vdc' not in listed, listed
        if SDK:
            cmd('mount -o bind /data/sdk/opt/aios-sdk /opt/aios-sdk')
            cmd('for driver in cc c++ clang clang++; do mount -o bind /data/sdk/usr/bin/$driver /usr/bin/$driver || break; done')
            cmd('grep -q -- "-L/usr/lib" /usr/bin/cc')
            vm.sendline(b'os')
            for label, keys in [('Choisissez', b'+' * 8 + b'\r'),
                                ('depuis les sources', b'++++++\r'),
                                ('cc OK (42)', None), ('c++ OK (42)', None),
                                ('pour revenir au menu', b'\r'),
                                ('Applications et développement', b'\x1b'), ('Choisissez', b'\x1b')]:
                vm.expect_exact(label.encode(), timeout=150)
                if keys:
                    vm.send(keys)
            vm.expect_exact(b'# ')
            cmd('dev --en help', 'compile, link')
            print('SDK menu: native C and C++ linked and executed as nobody', flush=True)
        if phase == 'profiles':
            if VK_PLUGIN:
                cmd('python3 -I -c \'import ctypes; ctypes.CDLL("/run/aios-slot/boot/libggml-vulkan.so").ggml_backend_init\'')
                cmd('test ! -e /dev/dri/renderD128')
            cmd('model disk /dev/vdd1', 'model list', answer='oui')
            cmd('model use disk:fixture.gguf', 'context=512 x 1')
            if VK_PLUGIN:
                cmd('grep libggml-vulkan.so /data/logs/llama-server.log')
                cmd('grep -q libggml-vulkan.so /proc/$(pidof llama-server)/maps || '
                    'grep -q "libggml-vulkan.so: ggml_backend_init returned NULL" /data/logs/llama-server.log')
                cmd('api status', 'backend=cpu')
                cmd('api test Once', 'tokens: 8')
                print('Vulkan initialization attempted without GPU; CPU generation OK', flush=True)
            cmd('ai estimate', 'KV=0.12 MiB')
            cmd('ai set context 4096', 'Contexte maximal', False)
            cmd('ai set context 1024', 'context=1024 x 1')
            vm.sendline(b'os')
            for label, keys in [('Choisissez', b'\r'), ('Modèles et serveur', b'+++++++\r'),
                                ('Flash Attention : auto/on/off', b'+++++\r'), ('parallel', b'2\r'),
                                ('pour revenir au menu', b'\r')]:
                vm.expect_exact(label.encode(), timeout=50)
                if label == 'pour revenir au menu':
                    assert b'context=1024 x 2' in vm.before
                vm.send(keys)
            vm.expect_exact('Modèles et serveur'.encode(), timeout=20)
            vm.send(b'\x1b')
            vm.expect_exact('Choisissez'.encode(), timeout=20)
            vm.send(b'\x1b')
            vm.expect_exact(b'# ')
            print('Advanced menu: context=1024 x 2', flush=True)

            def open_ai(offset):
                vm.sendline(b'os')
                vm.expect_exact('Choisissez'.encode(), timeout=20)
                vm.send(b'\r')
                vm.expect_exact('Modèles et serveur'.encode(), timeout=20)
                vm.send(b'+' * offset + b'\r')

            def escape_to(*titles):
                # Wait for each screen before the next Escape: TCG can drop a
                # second key while dialog tears down the previous window.
                for title in titles:
                    vm.send(b'\x1b')
                    vm.expect_exact(title if title == b'# ' else title.encode(), timeout=20)

            open_ai(21)  # last rows: mmproj, then publisher terms
            vm.expect_exact('Associer un projecteur'.encode(), timeout=20)
            vm.send(b'\r')
            vm.expect_exact('Chemin du GGUF mmproj'.encode(), timeout=20)
            vm.send(b'\x1b')
            vm.expect_exact('Modèles et serveur'.encode(), timeout=20)
            escape_to('Choisissez', b'# ')
            open_ai(22)
            vm.expect_exact('Conditions des éditeurs'.encode(), timeout=20)
            vm.expect_exact(b'huggingface.co', timeout=20)
            vm.send(b'\r')
            vm.expect_exact('Modèles et serveur'.encode(), timeout=20)
            escape_to('Choisissez', b'# ')
            print('Menu: multimodal projector path and publisher terms OK', flush=True)
            for label, offset, value in [('embeddings', 20, 'off'), ('jinja', 22, 'on')]:
                vm.sendline(b'os')
                vm.expect_exact('Choisissez'.encode(), timeout=20)
                vm.send(b'\r')
                vm.expect_exact('Modèles et serveur'.encode(), timeout=20)
                vm.send(b'+' * 7 + b'\r')
                # 'Paramètres avancés' also labels the AI menu row: wait for a
                # string that only the advanced menu draws.
                vm.expect_exact(b'K + V : f16', timeout=20)
                vm.send(b'+' * offset + b'\r')
                # The advanced menu row itself contains the label: wait for the
                # input box prompt (unique per item) before typing, otherwise
                # the keys are consumed by the still-open menu.
                vm.expect_exact(('Valeur pour ' + label).encode(), timeout=20)
                vm.send(value.encode() + b'\r')
                vm.expect_exact('Enregistré'.encode(), timeout=90)
                vm.expect_exact('Entrée pour revenir au menu'.encode(), timeout=20)
                vm.send(b'\r')
                # console_run returns to the outer AI menu, not the advanced menu.
                vm.expect_exact('Modèles et serveur'.encode(), timeout=20)
                escape_to('Choisissez', b'# ')
            print('Advanced menu: embeddings and jinja paths usable', flush=True)
            cmd('ai set embeddings on', 'HTTP OK')
            cmd('ai set pooling cls', 'HTTP OK')
            cmd('ai set pooling mean', 'HTTP OK')
            cmd('api embed Hello', 'Dimensions : 64')
            cmd('api test Once', 'Mode embeddings', False)
            cmd('api web', 'Mode embeddings', False)
            cmd('ai set embeddings off', 'HTTP OK')
            cmd('api test Once', 'tokens: 8')
            cmd('ai set jinja off', 'HTTP OK')
            cmd('api test Once', 'tokens: 8')
            cmd('ai set jinja on', 'HTTP OK')
            cmd('ai set chat-template /data/absent.jinja', 'illisible', False)
            cmd('printf \'{{ messages[0]["content"] }}\' >/data/simple.jinja && chmod 644 /data/simple.jinja')
            cmd('ai set chat-template /data/simple.jinja', 'HTTP OK')
            cmd('ai set chat-template auto', 'HTTP OK')
            cmd('python3 -I /usr/lib/nodia/tools_request.py', 'TOOLS_OK')
            print('Embeddings API, pooling, Jinja off/on, template file and tool schema OK', flush=True)

            for fmt in ['f16', 'q8_0', 'q4_0']:
                cmd('mv /data/logs/llama-server.log /data/logs/previous-test.log')
                cmd('ai set flash on' if fmt == 'f16' else 'ai set kv ' + fmt, 'HTTP OK')
                cmd('api test Once', 'tokens: 8')
                logline = cmd("grep 'cells, .*K (' /data/logs/llama-server.log | tail -1")
                assert f'K ({fmt})' in logline and f'V ({fmt})' in logline, logline
                cmd("grep -E 'flash_attn += enabled' /data/logs/llama-server.log")
                print('KV actual:', fmt, flush=True)
            cmd('ai set flash off', 'exige Flash Attention', False)
            cmd('ai set backend vulkan', 'Retour aux réglages', False)
            cmd('api test Once', 'tokens: 8')
            cmd('ai profile', '"parallel": 2')
            cmd('ai set top-k 17', 'HTTP OK')
            cmd('python3 -I /usr/lib/nodia/parallel_requests.py', 'T37_OK')
            stats = cmd('ai stats', 'En attente : 0')
            assert float(stats.split('Débit moyen : ')[1].split()[0]) > 0
            assert 'KV réel :' in stats and 'pic' in stats and 'swap' in stats, stats[-400:]
            print('T37: 2 processing + 1 queued, 3 completions, load stats OK', flush=True)
            cmd('ai set max-tokens 5', 'HTTP OK')
            cmd('api ask Once', 'tokens: 5')
            cmd('ai set cache-prompt off', 'HTTP OK')

            def rss_kb():
                out = cmd("awk '/VmRSS/{print \"MEM\", $2}' /proc/$(pidof llama-server)/status")
                return int(re.search(r'MEM (\d+)', out).group(1))

            cmd('ai set idle 3', 'HTTP OK')
            cmd('grep -q fixture.gguf /proc/$(pidof llama-server)/maps')
            before = rss_kb()
            cmd('sleep 5')
            cmd('ai stats', 'déchargé')
            after = rss_kb()
            cmd('test -r /proc/$(pidof llama-server)/maps && ! grep -q fixture.gguf /proc/$(pidof llama-server)/maps')
            assert after < before, (before, after)
            cmd('api test Once', 'tokens: 8')
            woke = rss_kb()
            assert woke > after, (after, woke)
            cmd('grep -q fixture.gguf /proc/$(pidof llama-server)/maps')
            print(f'E16: idle unload freed {before-after} KiB; wake reloaded {woke-after} KiB',
                  flush=True)
            cmd('ai set idle 0', 'HTTP OK')
            cmd('cp /run/nodia/library/fixture.gguf /data/models/second.gguf')
            cmd('python3 -I -c \'import sys;sys.path.insert(0,"/usr/lib/nodia");import engine;'
                'engine.launch=lambda *a,**k:(_ for _ in ()).throw(ValueError("injected"));'
                'engine.select_model(["second.gguf"])\'', 'Sélection précédente restaurée', False)
            cmd('test "$(readlink /data/models/current.gguf)" = /run/nodia/library/fixture.gguf')
            cmd('api test Once', 'tokens: 8')
            print('Profile generation, sleep, wake and model rollback OK', flush=True)
            cmd('ai stop')
        if phase == 'profile-reboot':
            cmd('api test Once', 'tokens: 8')
            cmd('ai profile', '"kv-v": "q4_0"')
            cmd('ai reset', 'context=512 x 1')
            cmd('api test Once', 'tokens: 8')
            vm.sendline(b'os')
            for label, keys in [('Choisissez', b'\r'), ('Modèles et serveur', b'+' * 18 + b'\r'),
                                ('Interrompre le serveur', b'\r'), ('pour revenir au menu', b'\r'),
                                ('Modèles et serveur', b'\x1b'), ('Choisissez', b'\x1b')]:
                vm.expect_exact(label.encode(), timeout=210)
                if label == 'pour revenir au menu':
                    assert b'Profil mesur' in vm.before and b'HTTP OK' in vm.before, vm.before[-600:]
                    assert 'Mesure réutilisée : cpu'.encode() in vm.before
                vm.send(keys)
            vm.expect_exact(b'# ')
            cmd('ai profile', '"threads":')
            cmd('ai retest', 'Mesure enregistrée : cpu')
            cmd('api test Once', 'tokens: 8')
            print('T40: optimized profile saved and CPU comparison reused', flush=True)
            for expected in ('relancé 1/2', 'relancé 2/2', 'arrêt après deux relances'):
                cmd('kill -9 $(pidof llama-server)')
                await_event(expected)
                if expected.startswith('relancé'):
                    cmd('api test Once', 'tokens: 8')
            cmd('test ! -e /run/nodia/watch && test -z "$(pidof llama-server)"')
            cmd('ai status', 'arrêt après deux relances')
            cmd('ai start', 'HTTP OK')
            cmd('kill -9 $(pidof llama-server)')
            await_event('relance 1/2')
            cmd('ai stop')
            cmd('sleep 5')
            cmd('test ! -e /run/nodia/watch && test -z "$(pidof llama-server)"')
            print('T24: two recoveries, bounded stop and manual cancellation OK', flush=True)
            cmd('ai start', 'HTTP OK')
            cmd('ai status', 'Supervision : ON')
            cmd('mv /run/nodia/backend /run/nodia/qa-backend')
            cmd('kill -9 $(pidof llama-server)')
            await_event('Supervision interrompue')
            cmd('ai status', 'Supervision interrompue')
            cmd('ai start', 'HTTP OK')
            cmd('kill -9 $(pidof llama-server)')
            await_event('relance 1/2')
            cmd('mv /data/models/current.gguf /data/models/qa-link')
            await_event('relance 2/2')
            cmd('mv /data/models/qa-link /data/models/current.gguf')
            await_event('relancé 2/2')
            cmd('api test Once', 'tokens: 8')
            cmd('ai stop')
            print('T24: watcher diagnostic and failed first retry recovery OK', flush=True)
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
                remote.expect(rb'avant:admin:([0-9]+)\r?\n')
                shell_pid = remote.match[1]
                cmd('echo 0 >/sys/fs/cgroup/nodia/memory.swap.max')
                cmd('echo 1048576 >/sys/fs/cgroup/nodia/memory.max')
                cmd('cat /sys/fs/cgroup/nodia/memory.events', 'oom_group_kill 1')
                cmd('grep -q "^populated 0" /sys/fs/cgroup/nodia/cgroup.events')
                remote.sendline(b'printf "apres:%s:%s\\n" "$(id -un)" "$$"; exit 0')
                remote.expect(rb'apres:admin:' + shell_pid + rb'\r?\n')
                remote.expect(pexpect.EOF)
                remote.close()
                assert remote.exitstatus == 0 and remote.signalstatus is None
                print('llama-server OOM: SSH remote PID', shell_pid.decode(), 'unchanged, rc=0', flush=True)
            finally:
                remote.close(force=True)
            cmd('ai status', 'Serveur au repos')
            await_event('Mémoire épuisée')
            cmd('test ! -e /run/nodia/watch && test -z "$(pidof llama-server)"')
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


name = 'sdk' if SDK else 'api' if API else 'network' if NETWORK else 'access' if ACCESS else 'profiles' if PROFILES else 'memory'
with tempfile.TemporaryDirectory(dir='work') as folder, open(f'logs/{name}-qemu.log', 'wb') as log:
    root = Path(folder).resolve()
    fixture(root)
    squash = BASE / 'rootfs.squashfs'
    if SUDO_TARGET:
        # Preserve ownership and setuid in the disposable guest only.
        run('fakeroot', 'sh', '-ec', '''
            unsquashfs -no-progress -processors 2 -d "$1/tree" "$2"
            cp -a "$3/usr/libexec/sudo" "$1/tree/usr/libexec/"
            install -m 4755 "$3/usr/bin/sudo" "$1/tree/usr/bin/"
            install -m 0755 "$3/usr/sbin/visudo" "$1/tree/usr/sbin/"
            install -m 0644 "$3/etc/sudo.conf" "$1/tree/etc/"
            install -m 0440 board/aios/overlay/etc/sudoers "$1/tree/etc/"
            mksquashfs "$1/tree" "$1/rootfs.squashfs" -noappend -no-progress -processors 2 -comp zstd
        ''', 'sdk', root, squash, SUDO_TARGET)
        squash = root / 'rootfs.squashfs'
    if NET_TARGET:
        run('fakeroot', 'bash', '-ec', '''
            unsquashfs -no-progress -processors 2 -d "$1/tree" "$2"
            cp -a "$3/usr/share/zoneinfo" "$1/tree/usr/share/"
            cp -a "$3/usr/lib"/lib{mnl,nftnl,nftables}.so* "$1/tree/usr/lib/"
            cp "$3/usr/bin/links" "$1/tree/usr/bin/"
            cp "$3/usr/sbin/nft" "$1/tree/usr/sbin/"
            cp board/aios/overlay/etc/nftables.conf "$1/tree/etc/"
            ln -sfn /run/localtime "$1/tree/etc/localtime"
            ln -sfn /run/timezone "$1/tree/etc/timezone"
            mksquashfs "$1/tree" "$1/rootfs.squashfs" -noappend -no-progress -processors 2 -comp zstd
        ''', 'net', root, squash, NET_TARGET)
        squash = root / 'rootfs.squashfs'
    for path in [KERNEL, squash, root / 'fixture.gz']:
        with path.open('rb') as f:
            log.write(f'{path.name} {hashlib.file_digest(f, "sha256").hexdigest()}\n'.encode())
    if NET_TARGET:
        qa = root / 'initfs/qa'
        for entry in sorted(qa.rglob('*')):
            if not entry.is_symlink() and entry.is_file():
                with entry.open('rb') as stream:
                    log.write(f'qa/{entry.relative_to(qa)} {hashlib.file_digest(stream, "sha256").hexdigest()}\n'.encode())
    table = disk(root / 'system', 24, [('BIOS_BOOT', 2), ('ESP', 128), ('SYS_A', 600),
                                      ('SYS_B', 600), ('CFG', 256), ('DATA', 0)])
    disk(root / 'blank', 24, [])
    replacement = disk(root / 'small', 23, [('WRONG', 128)])
    extra = disk(root / 'library', 1, [('LIBRARY', 0)])
    for subdir in ['slot/boot', 'cfg/ssh', 'data', 'models']:
        (root / subdir).mkdir(parents=True)
    shutil.copyfile(squash, root / 'slot/boot/rootfs.squashfs')
    if VK_PLUGIN:
        plugin = root / 'slot/boot/libggml-vulkan.so'
        shutil.copyfile(VK_PLUGIN, plugin)
        with plugin.open('rb') as f:
            log.write(f'{plugin.name} {hashlib.file_digest(f, "sha256").hexdigest()}\n'.encode())
    run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', root / 'id')
    shutil.copyfile(root / 'id.pub', root / 'cfg/test.pub')
    if ACCESS:
        run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', root / 'legacy')
        shutil.copyfile(root / 'legacy.pub', root / 'cfg/ssh/authorized_keys')
    create(root / 'models/fixture.gguf')
    ext4(root / 'small', replacement['WRONG'], root / 'data')
    if SDK:
        out = Path('output-cpu').resolve()
        cc = out / 'host/bin/x86_64-buildroot-linux-gnu-gcc'
        triple = subprocess.check_output([cc, '-dumpmachine'], text=True).strip()
        version = (out / 'staging/usr/bin/clang').resolve().name.removeprefix('clang-')
        run('package/aios-native-sdk/files/install-sdk', root / 'data/sdk', out / 'staging',
            out / 'host', cc, triple, version)
        for path in sorted(Path('package/aios-native-sdk/files').iterdir()):
            log.write(f'{path} {hashlib.sha256(path.read_bytes()).hexdigest()}\n'.encode())
    for part, source in [('SYS_A', 'slot'), ('CFG', 'cfg'), ('DATA', 'data')]:
        ext4(root / 'system', table[part], root / source)
    ext4(root / 'library', extra['LIBRARY'], root / 'models')
    phases = ('profiles', 'profile-reboot') if PROFILES else ('default', 'recovered', 'resized', 'live')
    if ACCESS:
        phases = ('access', 'access-reboot', 'access-disabled')
    if SDK:
        phases = ('sdk',)
    if NETWORK:
        if NET_TARGET:
            isolate_network()
        phases = ('network', 'network-reboot', 'network-fallback')
    if API:
        previous_keys = []
        phases = ('api', 'api-reboot', 'api-rotated')
    password = secrets.token_hex(14).encode() if ACCESS else None
    for phase in phases:
        boot(root, table, phase, log, password)
