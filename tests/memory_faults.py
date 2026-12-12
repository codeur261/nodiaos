"""Fault injection for tests/memory-qemu.py only. Never part of the overlay."""
import os
from pathlib import Path
import signal
import subprocess
import sys

if __name__ != '__main__' or Path(__file__).resolve() != Path('/usr/lib/nodia/memory_faults.py'):
    raise SystemExit('Guest fixture only')

sys.path.insert(0, '/usr/lib/nodia')
import disk_swap
import library

case = sys.argv[1]
if case == 'changed-disk':
    original = library.run

    def substitute(*args, **kwargs):
        if args[0] == 'mount':
            args = (*args[:-2], '/dev/vdc1', args[-1])
        return original(*args, **kwargs)

    library.run = substitute
    try:
        library.attach(library.identity('/dev/vdd1'))
    except ValueError as error:
        assert 'pendant le montage' in str(error) and not library.BASE.is_mount()
        print('REFUSED_WRONG_DISK')
    else:
        raise AssertionError('Accepted wrong device')
else:
    old = disk_swap.DATA / disk_swap.NAME
    before = old.stat().st_ino
    assert not disk_swap.active()
    original = subprocess.run

    def stage(*args, **kwargs):
        if args[0][0] == 'mkswap':
            if case == 'interrupt':
                os.sync()
                print('STAGING_BEFORE_MKSWAP', flush=True)
                signal.pause()
            raise subprocess.CalledProcessError(1, args[0])
        return original(*args, **kwargs)

    def no_space(*args):
        raise OSError(28, 'ENOSPC')

    if case == 'failed-allocation':
        os.posix_fallocate = no_space
    else:
        subprocess.run = stage
    try:
        disk_swap.provision(disk_swap.DATA, 1024**3)
    except (OSError, subprocess.CalledProcessError) as error:
        print('Expected:', error)
    else:
        raise AssertionError('Unexpected success')
    assert old.stat().st_ino == before and disk_swap.verify(old) == 16 * 1024**3
    print('OLD_SWAP_OK')
