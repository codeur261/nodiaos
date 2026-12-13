"""Local GGUF registry and pinned, resumable HTTPS downloads."""
import hashlib
import json
import os
import shutil
import struct
import tempfile
from pathlib import Path
import library
from common import CFG, CURRENT, DATA, MODELS, confirm, memory, mounted, require, root, run, save, tr
from gguf import metadata

CATALOG = json.loads(Path("/etc/aios/models.json").read_text())
RATE = CFG / 'download-kib'
MIB = 1024**2
RESERVE = 768 * MIB
PROJECTOR = '.mmproj.gguf'


def rate(value=None):
    if value is None:
        value = RATE.read_text().strip() if RATE.exists() else '0'
    require(value.isascii() and value.isdecimal() and len(value) <= 7 and int(value) <= 1048576,
            "Débit : 0 à 1048576 Kio/s", "Rate: 0 to 1048576 KiB/s")
    return int(value)


def show_rate(limit):
    print(tr("Limite par téléchargement :", "Limit per download:"),
          f"{limit} " + tr("Kio/s", "KiB/s") if limit else tr("illimité", "unlimited"))


def safe_name(name):
    require(name.endswith(".gguf") and "/" not in name and name.isprintable()
            and not name.startswith((".", "-")) and name != CURRENT.name
            and not name.endswith(PROJECTOR),
            "Nom GGUF invalide.", "Invalid GGUF name.")
    path = MODELS / name
    require(not path.is_symlink(), "Lien interdit.", "Symlink not allowed.")
    return path


def path_for(name):
    return safe_name(CATALOG.get(name, {}).get("file", name))


def companion(path):
    """Return the deterministic projector path for a local GGUF file."""
    require(path.name.endswith('.gguf'), 'Nom GGUF invalide.', 'Invalid GGUF name.')
    return path.with_name(path.name[:-5] + PROJECTOR)


def projector(path):
    """Installed companion as a regular, non-symlink file, else None.

    Never follow a symlink here: the path is later handed to the engine as
    the account ``aios`` and must obey the same policy as the main model.
    ``is_symlink`` is checked first so a link is never ``stat``-ed.
    """
    target = companion(path)
    if target.is_symlink():
        return None
    return target if target.is_file() else None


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


def memory_state():
    values = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, value = line.split(':', 1)
        values[key] = int(value.split()[0]) * 1024
    return values


def warn_size(size, name):
    """Warn, never block: swap is not guaranteed memory and the cgroup caps the engine."""
    state = memory_state()
    if size + RESERVE > state['MemAvailable']:
        print(tr(
            f"Attention : {name} pèse {size / MIB:.0f} Mio pour "
            f"{state['MemAvailable'] / MIB:.0f} Mio de RAM disponible. "
            "Le swap ne garantit pas la place ; vérifiez ai estimate et ai set memory.",
            f"Warning: {name} is {size / MIB:.0f} MiB for "
            f"{state['MemAvailable'] / MIB:.0f} MiB of available RAM. "
            "Swap is not guaranteed; check ai estimate and ai set memory."), flush=True)


def room(size):
    require(shutil.disk_usage(MODELS).free >= size + 16 * MIB,
            "Espace DATA insuffisant.", "Insufficient DATA space.")


def describe(key):
    item = CATALOG[key]
    details = ' '.join(str(item[k]) for k in ('params', 'kind') if item.get(k))
    context = item.get('context')
    print(f"{key:16} {item['bytes']/1000000:7.2f} MB  {item['file']}")
    if details or context:
        print('  ' + ' | '.join(part for part in (
            details, f"context {context}" if context else '') if part))
    if item.get('mmproj'):
        print('  ' + tr('projecteur multimodal', 'multimodal projector') +
              f": {item['mmproj']['file']} ({item['mmproj']['bytes']/1000000:.2f} MB)")
    if item.get('terms'):
        print('  ' + tr('conditions de l’éditeur :', 'publisher terms:') + ' ' + item['terms'])


def download(item, dest):
    """Fetch one pinned file if needed. The cache key is the expected SHA256."""
    require(not dest.is_symlink(), "Lien interdit.", "Symlink not allowed.")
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
    if remaining:
        limit = rate()
        show_rate(limit)
        throttle = ["--limit-rate", str(limit * 1024)] if limit else []
        run("curl", "-q", *throttle, "--proto", "=https", "--proto-redir", "=https", "-fL",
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


def pull(key):
    require(key in CATALOG, "Voir model search", "See model search")
    item = CATALOG[key]
    main = path_for(key)
    targets = [(item, main, key)]
    if item.get('mmproj'):
        targets.append((item['mmproj'], companion(main), key + ' projector'))
    describe(key)
    warn_size(sum(sub["bytes"] for sub, _, _ in targets),
              ' + '.join(dest.name for _, dest, _ in targets))
    # Verify every file already present even when its sibling must be fetched:
    # a corrupt existing half must not pass just because the other is missing.
    for sub, dest, label in targets:
        if dest.exists():
            download(sub, dest)
    missing = [(sub, dest, label) for sub, dest, label in targets if not dest.exists()]
    if missing:
        total = 0
        for sub, dest, label in missing:
            cache = DATA / "downloads" / (sub["sha256"] + ".part")
            remaining = max(0, sub["bytes"] - (cache.stat().st_size if cache.exists() else 0))
            total += remaining
        room(total)
        if total:
            confirm(tr("Télécharger", "Download") + f" {total:,} B (HTTPS) ?")
        for sub, dest, label in missing:
            print(label + ':', dest.name)
            download(sub, dest)
    print("model use", key)


def set_current(target):
    if target is None:
        CURRENT.unlink(missing_ok=True)
    else:
        with tempfile.TemporaryDirectory(dir=MODELS) as tmp:
            link = Path(tmp) / "link"
            link.symlink_to(target)
            link.replace(CURRENT)


def info(key, item):
    print(f"{'id':12} {key}")
    print(f"{'file':12} {item['file']} ({item['bytes']} B)")
    for label, field in (('params', 'params'), ('kind', 'kind'), ('context', 'context')):
        if item.get(field):
            print(f"{label:12} {item[field]}")
    if item.get('terms'):
        print(f"{'terms':12} {item['terms']}")
    if item.get('mmproj'):
        sub = item['mmproj']
        print(f"{'projector':12} {sub['file']} ({sub['bytes']} B)")
    path = path_for(key)
    if path.is_file():
        learn(path)
        proj = projector(path)
        if proj is not None:
            print(f"{'mmproj':12} {proj.name} " +
                  tr('installé', 'installed'))


def learn(path):
    try:
        info = metadata(path)
    except (ValueError, struct.error, KeyError, UnicodeDecodeError):
        print(tr('Métadonnées GGUF illisibles.', 'Unreadable GGUF metadata.'))
        return
    print(f"{'arch':12} {info['arch']} | tokenizer={info['tokenizer']} "
          f"| chat_template={info['template']}")
    print(f"{'context':12} {info['context_length']} | layers={info['block_count']} "
          f"| heads_kv={info['attention.head_count_kv']}")


def manage(action, args):
    if action == 'rate':
        require(len(args) <= 1, "model rate [Kio/s]", "model rate [KiB/s]")
        if args:
            root()
            mounted(CFG.parent)
            save(RATE, f"{rate(args[0])}\n", 0o644)
        return show_rate(rate())
    if action == 'disk':
        return library.manage(args)
    if action in ("search", "recommend", "terms"):
        term = " ".join(args).lower()
        if action == "recommend":
            print(f"RAM: {memory()} MiB | CPU |", tr("Estimation, sans benchmark", "Estimate, no benchmark"))
        for key, item in CATALOG.items():
            haystack = ' '.join(str(item.get(field, '')) for field in
                               ('file', 'kind', 'params')).lower()
            if action == 'terms' or term in (key + ' ' + haystack).lower():
                if action == 'terms':
                    print(f"{key:16} {item.get('terms', '-')}")
                else:
                    describe(key)
        if action == 'terms':
            return
        print(tr("tiny : test technique uniquement. Installation : model pull tiny",
                 "tiny: smoke test only. Install: model pull tiny"))
        return
    mounted(DATA)
    if action == "list":
        for p in library.files():
            print('*' if CURRENT.resolve() == p else ' ', library.PREFIX + p.name, p.stat().st_size,
                  '[mmproj]' if projector(p) is not None else '')
        for p in sorted(MODELS.glob("*.gguf")):
            if p != CURRENT and p.is_file() and not p.is_symlink():
                print("*" if CURRENT.resolve() == p else " ", p.name, p.stat().st_size,
                      '[mmproj]' if projector(p) is not None else '')
        if CURRENT.exists():
            print(CURRENT.resolve())
            proj = projector(CURRENT.resolve())
            if proj is not None:
                print(tr('Projecteur multimodal :', 'Multimodal projector:'), proj)
        else:
            print(tr("Aucun modèle actif. Tapez : aide model", "No active model. Type: help model"))
        return
    require(len(args) == 1, "Voir aide model", "See help model")
    name = args[0]
    if action == "info" and name in CATALOG:
        return info(name, CATALOG[name])
    if action in ("info", "verify"):
        p = library.find(name) if name.startswith(library.PREFIX) else path_for(name)
        item = next((i for i in CATALOG.values() if i["file"] == p.name), None)
        check(p, item)
        print(p.name, p.stat().st_size, "SHA256 OK" if item else "GGUF header OK")
        learn(p)
        if item and item.get('mmproj'):
            proj = projector(p)
            require(proj is not None, 'Projecteur absent ou invalide.', 'Projector missing or invalid.')
            check(proj, item['mmproj'])
            print(proj.name, proj.stat().st_size, "SHA256 OK")
        else:
            proj = projector(p)
            if proj is not None:
                print(tr('Projecteur présent :', 'Projector present:'), proj.name)
        return
    root()
    if action == "pull":
        return pull(name)
    if action == "import":
        source = Path(name)
        dest = path_for(source.name)
        check(source)
        warn_size(source.stat().st_size, source.name)
        room(source.stat().st_size)
        with tempfile.TemporaryDirectory(dir=MODELS) as tmp:
            staged = Path(tmp) / "file"
            shutil.copyfile(source, staged)
            check(staged)
            staged.chmod(0o644)
            os.link(staged, dest)
        print("model use", json.dumps(dest.name, ensure_ascii=False))
        return
    if action == "mmproj":
        require(len(args) == 1, "model mmproj /chemin | off", "model mmproj /path | off")
        require(CURRENT.is_file(), "Sélectionnez un modèle", "Select a model")
        require(CURRENT.resolve().parent == MODELS, "Modèle local requis", "Local model required")
        target = companion(CURRENT.resolve())
        if name in ('off', 'none'):
            target.unlink(missing_ok=True)
            print(tr('Projecteur retiré.', 'Projector removed.'))
            return
        source = Path(name)
        check(source)
        active = CURRENT.resolve()
        require(not (source.resolve() == active or
                     (source.stat().st_ino, source.stat().st_dev) == (active.stat().st_ino, active.stat().st_dev)),
                "Le modèle actif ne peut pas être son projecteur.",
                "The active model cannot be its projector.")
        require(source.resolve() != target.resolve(), "Même fichier", "Same file")
        require(not target.is_symlink(), "Lien interdit.", "Symlink not allowed.")
        room(source.stat().st_size)
        with tempfile.TemporaryDirectory(dir=MODELS) as tmp:
            staged = Path(tmp) / "file"
            shutil.copyfile(source, staged)
            check(staged)
            staged.chmod(0o644)
            os.link(staged, target)
        print(tr('Projecteur installé :', 'Projector installed:'), target.name)
        print("ai restart")
        return
    external = name.startswith(library.PREFIX)
    require(not external or action == 'use', 'Disque en lecture seule', 'Read-only disk')
    dest = library.find(name) if external else path_for(name)
    if action in ("rm", "remove"):
        require(dest != CURRENT.resolve(), "Modèle actif.", "Active model.")
        proj = companion(dest)
        require(proj.is_symlink() or not proj.is_dir(),
                "Compagnon : répertoire inattendu.", "Companion: unexpected directory.")
        if CURRENT.exists() and proj.exists() and not proj.is_symlink():
            active = CURRENT.resolve()
            require(not (proj.resolve() == active or
                         (proj.stat().st_ino, proj.stat().st_dev) == (active.stat().st_ino, active.stat().st_dev)),
                    "Projecteur actif.", "Active projector.")
        confirm(tr("Supprimer ", "Delete ") + dest.name + " ?")
        dest.unlink()
        proj.unlink(missing_ok=True)  # a symlink is removed as-is, never followed
    elif action == "use":
        check(dest, CATALOG.get(name))
        require(not CURRENT.exists() or CURRENT.is_symlink(),
                "Déplacez d'abord current.gguf.", "Move current.gguf first.")
        proj = projector(dest)
        size = dest.stat().st_size + (proj.stat().st_size if proj else 0)
        warn_size(size, dest.name + (' + ' + proj.name if proj else ''))
        item = CATALOG.get(name)
        if item and item.get('mmproj') and proj is None:
            print(tr("Projecteur absent : vision indisponible. model pull " + name,
                     "Projector missing: vision unavailable. model pull " + name), flush=True)
        set_current(dest if external else dest.name)
        print("GGUF :", dest.name)
    else:
        raise ValueError(tr("Voir aide model", "See help model"))
