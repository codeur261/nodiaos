"""Shared console utilities. No shell evaluation of settings or filenames."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

CFG = Path("/cfg/aios")
DATA = Path("/data")
MODELS = DATA / "models"
CURRENT = MODELS / "current.gguf"
RUN = Path("/run/nodia")
LANG = os.environ.get("AIOS_LANG", "fr")


def tr(fr, en):
    return en if LANG == "en" else fr


def require(ok, fr, en):
    if not ok:
        raise ValueError(tr(fr, en))


def root():
    require(os.geteuid() == 0, "Utilisez la console locale.", "Use the local console.")


def mounted(path):
    require(path.is_mount(), f"{path} non monté", f"{path} not mounted")


def run(*args, **kw):
    return subprocess.run(args, check=True, **kw)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def save(path, text, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(text.encode())
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else {}


def memory():
    return int(Path("/proc/meminfo").read_text().split()[1]) // 1024


def confirm(prompt):
    answer = input(prompt + tr(" [oui/non] ", " [yes/no] "))
    require(answer.strip().lower() in ("oui", "yes"), "Annulé.", "Cancelled.")
