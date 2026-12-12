"""Optional, read-only GGUF library. Never format or recover a filesystem."""
import json
import os
from pathlib import Path
import subprocess
from common import CFG, CURRENT, RUN, confirm, mounted, output, require, root, run, save, tr

CONFIG = CFG / 'library.json'
BASE = RUN / 'library'
PREFIX = 'disk:'


def files():
    if BASE.is_mount():
        for path in sorted(BASE.glob('*.gguf')):
            if not path.is_symlink() and path.is_file() and path.name.isprintable():
                yield path


def find(name):
    mounted(BASE)
    path = next((p for p in files() if PREFIX + p.name == name), None)
    require(path, 'GGUF externe absent', 'External GGUF not found')
    return path


def identity(dev, *, pass_fds=()):
    values = dict(line.split('=', 1) for line in
                  subprocess.check_output(['blkid', '-p', '-o', 'export', dev], text=True,
                                          pass_fds=pass_fds).splitlines() if '=' in line)
    require(values.get('TYPE') == 'ext4' and values.get('PART_ENTRY_UUID') and values.get('UUID'),
            'Partition ext4 avec PARTUUID requise', 'An ext4 partition with a PARTUUID is required')
    return dict(uuid=values['UUID'], partuuid=values['PART_ENTRY_UUID'])


def attach(ids):
    from storage import disks, running, swap_devices
    _, system, _ = running()
    devs = output('blkid', '-c', '/dev/null', '-t', 'PARTUUID=' + ids['partuuid'],
                  '-o', 'device').splitlines()
    require(len(devs) == 1, 'PARTUUID ambigu', 'Ambiguous PARTUUID')
    dev = devs[0]
    parts = [p for d in disks() if d['type'] == 'disk' and d['path'] != system['path']
             for p in d.get('children', []) if p['type'] == 'part' and p['path'] == dev]
    require(len(parts) == 1 and not any(parts[0]['mountpoints'] or []) and not parts[0].get('children')
            and parts[0]['maj:min'] not in swap_devices() and ids == identity(dev),
            'Partition utilisée ou non identifiée', 'Partition in use or not identified')
    BASE.mkdir(mode=0o755, exist_ok=True)
    sequence = Path('/sys/class/block') / parts[0]['name'] / '..' / 'diskseq'
    with open(dev, 'rb') as handle:
        seq = sequence.read_text()
        fd = handle.fileno()
        device = os.fstat(fd).st_rdev
        source = f'/proc/self/fd/{fd}'
        require(identity(source, pass_fds=(fd,)) == ids, 'Disque modifié', 'Disk changed')
        run('mount', '-t', 'ext4', '-o', 'ro,noload,nosuid,nodev,noexec', source, BASE, pass_fds=(fd,))
        try:
            require(BASE.is_mount() and BASE.stat().st_dev == device and sequence.read_text() == seq
                    and identity(source, pass_fds=(fd,)) == ids,
                    'Disque modifié pendant le montage', 'Disk changed while mounting')
        except BaseException:
            run('umount', BASE)
            raise


def manage(args):
    root()
    mounted(CFG.parent)
    if not args:
        print(CONFIG.read_text() if CONFIG.is_file() else '-')
        print(tr('Monté :', 'Mounted:'), BASE.is_mount())
        return
    require(len(args) == 1, 'model disk /dev/... | off', 'model disk /dev/... | off')
    if args == ['off']:
        if BASE.is_mount():
            run('umount', BASE)
        CONFIG.unlink(missing_ok=True)
        if CURRENT.is_symlink() and CURRENT.readlink().parent == BASE:
            CURRENT.unlink()
        return
    require(not BASE.is_mount(), 'Démontez avec model disk off', 'Run model disk off first')
    if args == ['boot']:
        if CONFIG.is_file():
            attach(json.loads(CONFIG.read_text()))
        return
    dev = Path(args[0]).resolve()
    require(dev.parent == Path('/dev') and dev.is_block_device(),
            'Partition requise', 'Partition required')
    ids = identity(dev)
    confirm(tr('Mémoriser en lecture seule', 'Remember read-only') + f' {dev} ({ids["uuid"]}) ?')
    attach(ids)
    try:
        save(CONFIG, json.dumps(ids))
    except OSError:
        subprocess.call(['umount', BASE])
        raise
    print('model list | model use disk:NAME.gguf')
