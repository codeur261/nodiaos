"""Installed IAOs: reserve a private ext4 swap file, independently of inference."""
import os
import json
from pathlib import Path
import stat
import subprocess
import sys

SWAP_MIB = 16 * 1024
MIB = 1024**2
DATA = Path("/data")
NAME = ".aios-swap"
CONFIG = Path("/cfg/aios/swap.json")
TUNING = Path("/proc/sys/vm/swappiness")


def settings():
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    if not isinstance(cfg, dict):
        raise ValueError("swap.json")
    return validate(cfg.get("gib", 16), cfg.get("swappiness", 60), cfg.get("zram", "off"))


def validate(gib, tuning, zram):
    if not (type(gib) is int and type(tuning) is int and 1 <= gib <= 256
            and 1 <= tuning <= 200 and zram in ("on", "off")):
        raise ValueError("Swap: 1–256 GiB, swappiness: 1–200, zram: on/off")
    return gib, tuning, zram


def configure(args):
    from common import mounted, require, root, save, tr
    root()
    mounted(DATA)
    mounted(Path("/cfg"))
    require("aios.live=1" not in Path("/proc/cmdline").read_text().split(),
            "Disponible après installation", "Available after installation")
    if args:
        if len(args) not in (2, 3):
            raise ValueError("ram swap GiB swappiness [on|off]")
        gib, tuning, zram = validate(int(args[0]), int(args[1]),
                                     args[2] if len(args) == 3 else settings()[2])
        current = (DATA / NAME).stat().st_size if active() else 0
        if current != gib * 1024 * MIB:
            check_space(DATA, gib * 1024 * MIB)
        save(CONFIG, json.dumps(dict(gib=gib, swappiness=tuning, zram=zram)))
        print(tr("Enregistré pour le prochain démarrage.", "Saved for next boot."))
    gib, tuning, zram = settings()
    print(tr("Prochain démarrage :", "Next boot:"), gib, "GiB | swappiness", tuning, "| zram", zram)
    print(tr("Actuellement :", "Current:"), "swappiness", TUNING.read_text().strip())
    print(Path("/proc/swaps").read_text())


def active():
    return any(row.split()[0] == str(DATA / NAME)
               for row in Path("/proc/swaps").read_text().splitlines()[1:])


def check_space(folder, extra):
    free = os.statvfs(folder)
    if extra > 0 and free.f_bavail * free.f_frsize < extra + 512 * MIB:
        raise ValueError("DATA : espace insuffisant pour créer le nouveau swap avant remplacement / insufficient staging space")


def verify(path):
    info = path.lstat()
    if not (stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and not info.st_mode & 0o077):
        raise ValueError("Fichier swap non conforme : " + str(path))
    fields = subprocess.check_output(['blkid', '-p', '-o', 'export', path]).splitlines()
    if b'TYPE=swap' not in fields or b'LABEL=IAOS_SWAP' not in fields:
        raise ValueError('Signature swap IAOs absente')
    return info.st_size


def provision(folder, size=SWAP_MIB * MIB):
    if not folder.is_mount() or folder.stat().st_uid or folder.stat().st_mode & 0o022:
        raise ValueError("DATA non monté ou non protégé")
    path = folder / NAME
    if path.is_symlink():
        raise ValueError('Lien swap interdit')
    # Preserve the previous file through allocation, formatting and fsync.
    staging = folder / (NAME + '.next')
    if staging.exists():
        info = staging.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_nlink != 1 or info.st_mode & 0o077:
            raise ValueError('Staging swap invalide')
        staging.unlink()
    if path.exists():
        if verify(path) == size:
            return path
        if folder == DATA and active():
            raise ValueError('Swap actif')
    check_space(folder, size)
    fd = os.open(staging, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    try:
        os.posix_fallocate(fd, 0, size)
        subprocess.run(['mkswap', '-L', 'IAOS_SWAP', staging], check=True)
        os.fsync(fd)
        if verify(staging) != size:
            raise ValueError('Taille swap incorrecte')
        staging.replace(path)
        directory = os.open(folder, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.close(fd)
        staging.unlink(missing_ok=True)
    return path


def add_zram():
    # Do not stack two compression mechanisms. Leave DATA active even if
    # this optional module, its device node or its compressor is unavailable.
    zswap = Path('/sys/module/zswap/parameters/enabled')
    if zswap.exists() and zswap.read_text().strip() in ('Y', '1'):
        raise ValueError("zswap actif / active")
    subprocess.run(['modprobe', 'zram'], check=True)
    sysfs = Path('/sys/block/zram0')
    if int((sysfs / 'disksize').read_text()) != 0:
        raise ValueError('zram0 occupé / busy')
    ram = int(Path('/proc/meminfo').read_text().split()[1]) // 1024
    size = min(2048, ram // 4) * MIB
    (sysfs / 'disksize').write_text(str(size))
    (sysfs / 'mem_limit').write_text(str(size // 2))
    subprocess.run(['mkswap', '/dev/zram0'], check=True)
    subprocess.run(['swapon', '-p', '100', '/dev/zram0'], check=True)


if __name__ == "__main__":
    if "aios.live=1" in Path("/proc/cmdline").read_text().split():
        sys.exit(0)
    try:
        try:
            gib, tuning, zram = settings()
        except (ValueError, OSError) as error:
            print('IAOs: swap.json invalide / invalid:', error)
            gib, tuning, zram = 16, 60, 'off'
        try:
            path = provision(DATA, gib * 1024 * MIB)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print("IAOs: redimensionnement impossible :", error)
            path = DATA / NAME
            verify(path)
        if not active():
            subprocess.run(["swapon", path], check=True)
        if not active():
            raise ValueError("activation non confirmée")
        TUNING.write_text(str(tuning))
        print("IAOs: swap DATA", path.stat().st_size // MIB, "MiB OK")
        if zram == 'on':
            try:
                add_zram()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                print('IAOs: zram OFF:', error)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"IAOs: ERREUR swap DATA : {error}")
