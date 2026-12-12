"""Linux host test with two private network namespaces (Python >= 3.12)."""
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
import pexpect

if sys.argv[1:] != ['--isolated']:
    os.execvp('unshare', ['unshare', '-Urn', sys.executable, __file__, '--isolated'])

# Never modify the calling namespace, even if invoked with --isolated.
os.unshare(os.CLONE_NEWNET)
sys.path.insert(0, str(Path('board/aios/overlay/usr/lib/nodia').resolve()))
import sharing
sharing.RULES = Path('board/aios/overlay/etc/nftables.conf')


def run(*args):
    subprocess.run(args, check=True)


server = os.open('/proc/self/ns/net', os.O_RDONLY)
run('ip', 'link', 'add', 'lan', 'type', 'veth', 'peer', 'name', 'peer')
run('ip', 'addr', 'add', '192.0.2.1/24', 'dev', 'lan')
run('ip', 'link', 'set', 'lan', 'up')
listeners = [socket.create_server(('192.0.2.1', port)) for port in (22, 8080, 8081)]
os.unshare(os.CLONE_NEWNET)
client = os.open('/proc/self/ns/net', os.O_RDONLY)
subprocess.run(['nsenter', '--net=/proc/%s/fd/%s' % (os.getpid(), server),
                'ip', 'link', 'set', 'peer', 'netns', str(os.getpid())], check=True)
run('ip', 'addr', 'add', '192.0.2.2/24', 'dev', 'peer')
run('ip', 'link', 'set', 'peer', 'up')
os.setns(server, os.CLONE_NEWNET)


def check(*allowed):
    os.setns(client, os.CLONE_NEWNET)
    for listener in listeners:
        address = listener.getsockname()
        try:
            socket.create_connection(address, timeout=0.6).close()
        except TimeoutError:
            assert address[1] not in allowed, address
        else:
            assert address[1] in allowed, address
            listener.accept()[0].close()
    os.setns(server, os.CLONE_NEWNET)
    print('TCP accepted:', allowed)


check(22, 8080, 8081)
rules = sharing.RULES
sharing.RULES = rules.with_suffix('.missing')
try:
    sharing.firewall(8080)
    raise AssertionError('missing policy accepted')
except ValueError:
    print('Missing policy refused')
sharing.RULES = rules
run('nft', '-f', rules)
run('nft', 'chain', 'inet', 'iaos', 'input', '{ policy accept; }')
try:
    sharing.firewall(8080)
    raise AssertionError('permissive policy accepted')
except ValueError:
    print('Permissive policy refused')
run('nft', '-f', rules)
run('nft', 'insert', 'rule', 'inet', 'iaos', 'input', 'accept')
try:
    sharing.check_firewall()
    raise AssertionError('unconditional accept allowed')
except ValueError:
    print('Unexpected accept rule refused')
for _ in range(2):
    run('nft', '-f', sharing.RULES)
check(22)
sharing.firewall(8080)
check(22, 8080)
sharing.firewall(8081)
check(22, 8081)
sharing.firewall()
check(22)

with tempfile.TemporaryDirectory() as directory:
    net = Path(directory) / 'net'
    net.write_text('#!/usr/bin/python3\nimport sys\n'
                   'sys.path.insert(0, "board/aios/overlay/usr/lib/nodia")\n'
                   'from network import network\nnetwork("net", sys.argv[2], [])\n')
    net.chmod(0o755)
    env = dict(os.environ, TERM='xterm', PATH=directory + ':' + os.environ['PATH'])
    menu = pexpect.spawn('sh', ['package/aios-installer/files/aios-setup', '--fr'],
                         env=env, timeout=8, encoding='utf-8')
    try:
        menu.expect_exact('Choisissez')
        menu.send('+' * 5 + '\r')
        menu.expect_exact('profils Wi-Fi')
        menu.send('+' * 18 + '\r')
        menu.expect_exact('api_ports')
        menu.expect_exact('policy drop')
        print('Firewall menu: live rules displayed')
    except pexpect.TIMEOUT:
        print(menu.before[-4000:])
        raise
    finally:
        menu.close(force=True)
