"""Run only in the disposable QEMU guest with the injected account database."""
import ctypes
import getpass
import os
import pty
import subprocess
import sys

sys.path.insert(0, '/usr/lib/nodia')
import admin


def verify(password):
    assert admin.RUNTIME.samefile(admin.SHADOW)
    shadow = dict(row.split(':')[:2] for row in admin.SHADOW.read_text().splitlines())
    encoded = shadow['admin'].encode()
    assert encoded == admin.HASH.read_bytes().strip()
    crypt = ctypes.CDLL('libcrypt.so.2').crypt
    crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    crypt.restype = ctypes.c_char_p
    assert crypt(password, encoded) == encoded
    assert crypt(password + b'x', encoded) != encoded


def fault(which, password):
    run, save = admin.run, admin.save
    injected = False

    def intercept(command, *args):
        nonlocal injected
        if command == which and not injected:
            injected = True
            raise OSError('injected')
        return run(command, *args)

    def write(path, data):
        nonlocal injected
        if path == admin.HASH and which in ('save', 'fsync') and not injected:
            if which == 'fsync':
                save(path, data)
            injected = True
            raise OSError('injected')
        save(path, data)

    admin.run, admin.save = intercept, write
    try:
        value = subprocess.check_output(['mkpasswd', '-m', 'yescrypt', '-s'], input=password + b'x\n')
        admin.activate(value.decode().strip(), persist=True)
        raise AssertionError('fault not triggered')
    except OSError as error:
        assert injected and str(error) == 'injected'
    finally:
        admin.run, admin.save = run, save
    verify(password)
    print('ROLLBACK_OK', which)


password = getpass.getpass('Verify: ').encode()
verify(password)
print('LIBCRYPT_OK')
if len(sys.argv) > 1:
    for operation in ('save', 'fsync', 'umount', 'mount'):
        fault(operation, password)
    master, slave = pty.openpty()
    try:
        refused = subprocess.run(['sshctl', '--en', 'password'], stdin=slave,
                                 capture_output=True, timeout=10)
        assert refused.returncode != 0 and b'installed system console' in refused.stderr
    finally:
        os.close(master)
        os.close(slave)
    print('ROOT_PTY_REFUSED')
