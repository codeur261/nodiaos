"""Installed IAOs: reserve a private ext4 swap file, independently of inference."""
import os
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

SWAP_MIB = 16 * 1024
MIB = 1024**2
DATA = Path("/data")
NAME = ".aios-swap"
CONFIG = Path("/cfg/aios/swap.json")
TUNING = Path("/proc/sys/vm/swappiness")


def settings():
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    return validate(cfg.get("gib", 16), cfg.get("swappiness", 60))


def validate(gib, tuning):
    if not (1 <= gib <= 256 and 1 <= tuning <= 200):
        raise ValueError("Swap: 1–256 GiB, swappiness: 1–200")
    return gib, tuning


def configure(args):
    from common import mounted, require, root, save, tr
    root()
    mounted(DATA)
    mounted(Path("/cfg"))
    require("aios.live=1" not in Path("/proc/cmdline").read_text().split(),
            "Disponible après installation", "Available after installation")
    if args:
        if len(args) != 2:
            raise ValueError("ram swap GiB swappiness")
        gib, tuning = validate(*map(int, args))
        current = (DATA / NAME).stat().st_size if active() else 0
        check_space(DATA, gib * 1024 * MIB - current)
        save(CONFIG, json.dumps(dict(gib=gib, swappiness=tuning)))
        print(tr("Enregistré pour le prochain démarrage.", "Saved for next boot."))
    gib, tuning = settings()
    print(tr("Prochain démarrage :", "Next boot:"), gib, "GiB | swappiness", tuning)
    print(tr("Actuellement :", "Current:"), "swappiness", TUNING.read_text().strip())
    print(Path("/proc/swaps").read_text())


def active():
    return any(row.split()[0] == str(DATA / NAME)
               for row in Path("/proc/swaps").read_text().splitlines()[1:])


def check_space(folder, extra):
    free = os.statvfs(folder)
    if extra > 0 and free.f_bavail * free.f_frsize < extra + 512 * MIB:
        raise ValueError("DATA : espace insuffisant / insufficient space")


def provision(folder, size=SWAP_MIB * MIB):
    if not folder.is_mount() or folder.stat().st_uid or folder.stat().st_mode & 0o022:
        raise ValueError("DATA non monté ou non protégé")
    path = folder / NAME
    if not path.exists():
        check_space(folder, size)
        with tempfile.NamedTemporaryFile(dir=folder) as tmp:
            os.fchmod(tmp.fileno(), 0o600)
            os.posix_fallocate(tmp.fileno(), 0, size)
            subprocess.run(["mkswap", "-L", "IAOS_SWAP", tmp.name], check=True)
            os.fsync(tmp.fileno())
            os.link(tmp.name, path)
    info = path.lstat()
    if not (stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and not info.st_mode & 0o077):
        raise ValueError("Fichier swap non conforme : " + str(path))
    if info.st_size != size:
        if active() or subprocess.check_output(
                ["blkid", "-p", "-s", "LABEL", "-o", "value", path]).strip() != b"IAOS_SWAP":
            raise ValueError("Swap actif ou non géré par IAOs")
        check_space(folder, size - info.st_size)
        with path.open("r+b") as f:
            if size > info.st_size:
                os.posix_fallocate(f.fileno(), 0, size)
            else:
                f.truncate(size)
            subprocess.run(["mkswap", "-L", "IAOS_SWAP", path], check=True)
            os.fsync(f.fileno())
    return path


if __name__ == "__main__":
    if "aios.live=1" in Path("/proc/cmdline").read_text().split():
        sys.exit(0)
    try:
        gib, tuning = settings()
        try:
            path = provision(DATA, gib * 1024 * MIB)
        except (OSError, ValueError) as error:
            print("IAOs: redimensionnement impossible :", error)
            path = provision(DATA, (DATA / NAME).stat().st_size)
        if not active():
            subprocess.run(["swapon", path], check=True)
        if not active():
            raise ValueError("activation non confirmée")
        TUNING.write_text(str(tuning))
        print("IAOs: swap DATA", path.stat().st_size // MIB, "MiB OK")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"IAOs: ERREUR swap DATA : {error}")
