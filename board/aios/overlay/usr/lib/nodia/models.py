"""Local GGUF registry and pinned, resumable HTTPS downloads."""
import hashlib
import json
import os
import shutil
import struct
import tempfile
import library
from pathlib import Path
from common import CURRENT, DATA, MODELS, confirm, memory, mounted, require, root, run, tr

CATALOG = json.loads(Path("/etc/aios/models.json").read_text())


def path_for(name):
    name = CATALOG.get(name, {}).get("file", name)
    require(name.endswith(".gguf") and "/" not in name and name.isprintable()
            and not name.startswith((".", "-")) and name != CURRENT.name,
            "Nom GGUF invalide.", "Invalid GGUF name.")
    path = MODELS / name
    require(not path.is_symlink(), "Lien interdit.", "Symlink not allowed.")
    return path


def check(path, expected=None):
    require(path.is_file(), f"Fichier absent : {path}", f"File not found: {path}")
    with path.open("rb") as f:
        header = f.read(24)
        require(len(header) == 24, "GGUF tronqué.", "Truncated GGUF.")
        magic, version, tensors, fields = struct.unpack("<4sIQQ", header)
        size = path.stat().st_size
        require(magic == b"GGUF" and version in (2, 3) and tensors and fields
                and (fields + tensors) * 12 < size, "GGUF invalide.", "Invalid GGUF.")
        if expected:
            require(size == expected["bytes"], "Taille incorrecte.", "Size mismatch.")
            f.seek(0)
            require(hashlib.file_digest(f, "sha256").hexdigest() == expected["sha256"],
                    "SHA256 incorrect.", "SHA256 mismatch.")


def room(size):
    require(shutil.disk_usage(MODELS).free >= size + 16 * 1024**2,
            "Espace DATA insuffisant.", "Insufficient DATA space.")


def describe(key):
    item = CATALOG[key]
    print(f"{key:16} {item['bytes']/1000000:7.2f} MB  {item['file']}")


def pull(key):
    require(key in CATALOG, "Voir model search", "See model search")
    item = CATALOG[key]
    dest = path_for(key)
    if dest.exists():
        check(dest, item)
        print("SHA256 OK:", dest)
        return
    cache = DATA / "downloads"
    cache.mkdir(mode=0o700, exist_ok=True)
    part = cache / (item["sha256"] + ".part")
    offset = part.stat().st_size if part.exists() else 0
    remaining = item["bytes"] - offset
    require(remaining >= 0, "Fichier partiel trop long.", "Oversized partial file.")
    room(remaining)
    describe(key)
    if remaining:
        confirm(tr("Télécharger", "Download") + f" {remaining:,} B (HTTPS) ?")
        run("curl", "--proto", "=https", "--proto-redir", "=https", "-fL",
            "--connect-timeout", "15", "--speed-time", "45", "--speed-limit", "256",
            "--max-filesize", str(item["bytes"]), "--continue-at", "-",
            "--output", part, item["url"])
    try:
        check(part, item)
    except ValueError:
        part.unlink(missing_ok=True)
        raise
    part.chmod(0o644)
    os.link(part, dest)
    part.unlink()
    print("SHA256 OK:", dest)
    print("model use", key)


def set_current(target):
    if target is None:
        CURRENT.unlink(missing_ok=True)
    else:
        with tempfile.TemporaryDirectory(dir=MODELS) as tmp:
            link = Path(tmp) / "link"
            link.symlink_to(target)
            link.replace(CURRENT)


def manage(action, args):
    if action == 'disk':
        return library.manage(args)
    if action in ("search", "recommend"):
        term = " ".join(args).lower()
        if action == "recommend":
            print(f"RAM: {memory()} MiB | CPU |", tr("Estimation, sans benchmark", "Estimate, no benchmark"))
        for key, item in CATALOG.items():
            if term in (key + " " + item["file"]).lower():
                describe(key)
        print(tr("tiny : test technique uniquement. Installation : model pull tiny",
                 "tiny: smoke test only. Install: model pull tiny"))
        return
    mounted(DATA)
    if action == "list":
        for p in library.files():
            print('*' if CURRENT.resolve() == p else ' ', library.PREFIX + p.name, p.stat().st_size)
        for p in sorted(MODELS.glob("*.gguf")):
            if p != CURRENT and p.is_file() and not p.is_symlink():
                print("*" if CURRENT.resolve() == p else " ", p.name, p.stat().st_size)
        if CURRENT.exists():
            print(CURRENT.resolve())
        else:
            print(tr("Aucun modèle actif. Tapez : aide model", "No active model. Type: help model"))
        return
    require(len(args) == 1, "Voir aide model", "See help model")
    name = args[0]
    if action == "info" and name in CATALOG:
        print(json.dumps(CATALOG[name], indent=2))
        return
    if action in ("info", "verify"):
        p = library.find(name) if name.startswith(library.PREFIX) else path_for(name)
        item = next((i for i in CATALOG.values() if i["file"] == p.name), None)
        check(p, item)
        print(p.name, p.stat().st_size, "SHA256 OK" if item else "GGUF header OK")
        return
    root()
    if action == "pull":
        return pull(name)
    if action == "import":
        source = Path(name)
        dest = path_for(source.name)
        check(source)
        room(source.stat().st_size)
        with tempfile.TemporaryDirectory(dir=MODELS) as tmp:
            staged = Path(tmp) / "file"
            shutil.copyfile(source, staged)
            check(staged)
            staged.chmod(0o644)
            os.link(staged, dest)
        print("model use", json.dumps(dest.name, ensure_ascii=False))
        return
    external = name.startswith(library.PREFIX)
    require(not external or action == 'use', 'Disque en lecture seule', 'Read-only disk')
    dest = library.find(name) if external else path_for(name)
    if action in ("rm", "remove"):
        require(dest != CURRENT.resolve(), "Modèle actif.", "Active model.")
        confirm(tr("Supprimer ", "Delete ") + dest.name + " ?")
        dest.unlink()
    elif action == "use":
        check(dest, CATALOG.get(name))
        require(not CURRENT.exists() or CURRENT.is_symlink(),
                "Déplacez d'abord current.gguf.", "Move current.gguf first.")
        set_current(dest if external else dest.name)
        print("GGUF :", dest.name)
    else:
        raise ValueError(tr("Voir aide model", "See help model"))
