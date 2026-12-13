"""Install a GPT disk, or update the inactive system slot on the running disk."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import tempfile
import time
from disk_swap import provision, SWAP_MIB
from common import CFG, RUN, memory, mounted, output, require, root, run, save, tr

SLOT = Path("/run/aios-slot")
FILES = ("vmlinuz", "initramfs.cpio.gz", "rootfs.squashfs")
LABELS = ("BIOS_BOOT", "ESP", "SYS_A", "SYS_B", "CFG", "DATA")
TRUST = CFG / "release.signers"
MIB = 1024**2
LIVE = "aios.live=1" in Path("/proc/cmdline").read_text().split()


def disks():
    cols = "NAME,PATH,MAJ:MIN,TYPE,RO,SIZE,MODEL,SERIAL,WWN,MOUNTPOINTS,PARTUUID,PARTLABEL,UUID"
    return json.loads(output("lsblk", "--json", "-b", "-o", cols))["blockdevices"]


def running():
    require(not LIVE, "Mise à jour indisponible en Live.", "Updates disabled on live media.")
    mounted(SLOT)
    args = dict(a.split("=", 1) for a in Path("/proc/cmdline").read_text().split() if "=" in a)
    active = args.get("aios.slot")
    require(active in ("A", "B"), "Slot inconnu", "Unknown slot")
    dev = SLOT.stat().st_dev
    matches = []
    for disk in disks():
        if disk["type"] != "disk":
            continue
        parts = {p["partlabel"]: p for p in disk.get("children", [])}
        if set(parts) != set(LABELS) or len(disk["children"]) != 6:
            continue
        if parts["SYS_" + active]["maj:min"] != f"{os.major(dev)}:{os.minor(dev)}":
            continue
        if all(args.get(k) == "PARTUUID=" + str(parts[name]["partuuid"])
               for k, name in (("root", "SYS_" + active), ("aios.esp", "ESP"),
                               ("aios.cfg", "CFG"), ("aios.data", "DATA"))):
            matches.append((disk, parts))
    require(len(matches) == 1, "Disque de démarrage ambigu.", "Ambiguous boot disk.")
    return active, *matches[0]


@contextlib.contextmanager
def mount(dev, fs="ext4", readonly=False):
    point = Path(tempfile.mkdtemp(dir=RUN))
    try:
        if fs == "ext4" and not readonly:
            code = subprocess.call(["e2fsck", "-p", dev])
            require(code in (0, 1), "Erreur ext4", "ext4 check failed")
        options = "ro,noload" if readonly else "rw"
        run("mount", "-t", fs, "-o", options + ",nosuid,nodev,noexec", dev, point)
        try:
            yield point
        finally:
            run("umount", point)
    finally:
        if not point.is_mount():
            point.rmdir()


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_slot(dest, source, manifest, sig=None, fetch=None):
    boot = dest / "boot"
    require(not boot.is_symlink(), "Slot invalide", "Invalid slot")
    boot.mkdir(exist_ok=True)
    # Never write via an existing symlink or hardlink. Only the inactive slot is touched.
    for name in FILES:
        target = boot / name
        target.unlink(missing_ok=True)
        with target.open("xb") as out:
            if fetch:
                fetch(name, out)
            else:
                with (source / name).open("rb") as src:
                    shutil.copyfileobj(src, out, MIB)
            os.fsync(out.fileno())
        require(digest(target) == manifest["sha256"][name], f"SHA256 invalide : {name}",
                f"SHA256 mismatch: {name}")
    save(dest / "manifest.json", json.dumps(manifest, sort_keys=True), 0o644)
    if sig:
        save(dest / "manifest.json.sig", sig, 0o644)
    os.sync()


def memory_devices():
    table = Path("/sys/firmware/dmi/tables/DMI")
    if not table.exists():
        return
    data = table.read_bytes()
    offset = 0
    while offset + 4 <= len(data):
        kind, length = data[offset:offset + 2]
        if kind == 127 or length < 4 or offset + length > len(data):
            break
        if kind == 17 and length >= 14:
            yield data[offset:offset + length]
        end = data.find(b"\0\0", offset + length)
        if end < 0:
            break
        offset = end + 2


def capacity():
    # SMBIOS reports installed memory, unlike MemTotal which excludes kernel reservations.
    total = 0
    for raw in memory_devices():
        size = struct.unpack_from("<H", raw, 12)[0]
        if size == 0x7fff and len(raw) >= 32:
            total += struct.unpack_from("<I", raw, 28)[0] & 0x7fffffff
        elif size < 0x8000:
            total += size
    # x86 firmware RAM ranges include kernel allocations, but exclude PCI holes.
    # Account for the legacy sub-MiB reserved hole without rounding GiB up.
    if not total:
        size = 0
        for d in Path("/sys/firmware/memmap").glob("[0-9]*"):
            if (d / "type").read_text().strip() == "System RAM":
                size += int((d / "end").read_text(), 0) - int((d / "start").read_text(), 0) + 1
        total = (size + MIB - 1) // MIB
    return total if total and memory() >= total * .85 else memory()


def swap_devices():
    """Resolve swap files and partitions to their backing block device IDs.

    Stacked devices are already excluded through holders below. Never guess
    which disk holds an inaccessible file or an unresolvable filesystem.
    """
    ids = set()
    for row in Path('/proc/swaps').read_text().splitlines()[1:]:
        name = row.split()[0]
        for escape, char in ((r'\040', ' '), (r'\011', '\t'), (r'\012', '\n'), (r'\134', '\\')):
            name = name.replace(escape, char)
        info = os.stat(name)
        dev = info.st_rdev if stat.S_ISBLK(info.st_mode) else info.st_dev
        number = f"{os.major(dev)}:{os.minor(dev)}"
        require((Path('/sys/dev/block') / number).exists(),
                "Support du swap inconnu", "Unknown swap backing device")
        ids.add(number)
    return ids


def eligible(disk, live, swaps):
    if disk["type"] != "disk" or disk["ro"] or disk["path"] == live["path"]:
        return False
    node = Path("/sys/class/block") / disk["name"]
    if not (node / "device").exists():
        return False
    if not (node / "diskseq").exists() or (node / "queue/logical_block_size").read_text().strip() != "512":
        return False
    for dev in [disk] + disk.get("children", []):
        if dev["maj:min"] in swaps:
            return False
        if any(dev["mountpoints"] or []) or dev.get("children") or dev["type"] not in ("disk", "part"):
            return False
        if any((Path("/sys/class/block") / dev["name"] / "holders").iterdir()):
            return False
    return disk["size"] >= 24 * 1024**3


def candidates():
    swaps = swap_devices()
    if LIVE:
        mounted(SLOT)
        dev = SLOT.stat().st_dev
        matches = [d for d in disks() if d["type"] == "disk" and any(
            p["maj:min"] == f"{os.major(dev)}:{os.minor(dev)}" for p in d.get("children", []))]
        require(len(matches) == 1, "Support Live ambigu", "Ambiguous live medium")
        live = matches[0]
    else:
        _, live, _ = running()
    return {d["path"]: d for d in disks() if eligible(d, live, swaps)}


CFG_COPY = ('hostname', 'keymap', 'lang', 'download-kib', 'engine.json', 'timezone')


def network_snapshot():
    """Prepare and validate the Live user's selection before disk erasure."""
    if not CFG.parent.is_mount() or CFG.is_symlink():
        return {}
    files = {}
    profile = CFG / 'network.json'
    if profile.is_file() and not profile.is_symlink():
        files[profile.name] = profile.read_bytes()
    wireless = json.loads(files.get('network.json', b'{}')).get('wireless')
    wifi = CFG / 'wifi.json'
    if LIVE and wifi.is_file() and not wifi.is_symlink():
        from network import render_wpa, wifi_state
        data = wifi_state()
        if data.get('networks'):
            answer = input(tr(
                'Copier les profils Wi-Fi, mots de passe et certificats sur le disque choisi ? [oui/N] ',
                'Copy Wi-Fi profiles, passwords and certificates to the selected disk? [yes/N] '))
            if answer.strip().lower() in ('oui', 'yes'):
                files['wifi.json'] = json.dumps(data, sort_keys=True).encode()
                files['wifi.conf'] = render_wpa(data).encode()
                certs = CFG / 'wifi-certs'
                for net in data['networks']:
                    for field in ('ca', 'client', 'key'):
                        if not net.get(field):
                            continue
                        src = Path(net[field])
                        require(src.parent == certs and not certs.is_symlink()
                                and not src.is_symlink() and src.is_file()
                                and 0 < src.stat().st_size <= 1024**2,
                                'Certificat Wi-Fi invalide', 'Invalid Wi-Fi certificate')
                        files[str(src.relative_to(CFG))] = src.read_bytes()
    if wireless and 'wifi.conf' not in files:
        files.pop('network.json')
        print(tr('Wi-Fi non transféré : DHCP filaire au démarrage.',
                 'Wi-Fi not transferred: wired DHCP at boot.'))
    return files


def provision_cfg(dest, network):
    """Copy user-chosen settings to the target CFG. Generated secrets (SSH host
    keys, API key, TLS key) are NOT copied: they are recreated on first boot."""
    dest = Path(dest)
    if not CFG.parent.is_mount():
        return
    settings = dest / 'aios'
    settings.mkdir(mode=0o755, exist_ok=True)
    for name, content in network.items():
        target = settings / name
        target.parent.mkdir(mode=0o700, exist_ok=True)
        with target.open('xb') as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(content)
    for name in CFG_COPY:
        path = CFG / name
        if path.is_file() and not path.is_symlink():
            shutil.copyfile(path, settings / name)
            os.chmod(settings / name, stat.S_IMODE(path.stat().st_mode) & 0o644)
    admin = CFG.parent / 'ssh' / 'admin_authorized_keys'
    if admin.is_file() and not admin.is_symlink():
        (dest / 'ssh').mkdir(mode=0o700, exist_ok=True)
        shutil.copyfile(admin, dest / 'ssh' / 'admin_authorized_keys')
        os.chmod(dest / 'ssh' / 'admin_authorized_keys', 0o644)


def install(target, remote=None):
    root()
    devices = candidates()
    cores = {(p.read_text(), (p.parent / "physical_package_id").read_text())
             for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/topology/core_id")}
    ram = capacity() or memory()
    print(f"{len(cores)} cores | {ram} MiB | x86_64", flush=True)
    if target in ("", "list"):
        print(tr("Disques disponibles : 24 Gio minimum, swap 16 Gio", "Available disks: 24 GiB minimum, swap 16 GiB"))
        for item in devices.values():
            print(item["path"], item["model"], item["serial"], item["size"], "B")
        if not devices:
            print(tr("Aucun disque indépendant disponible.", "No independent disk available."))
        print("install-os /dev/...")
        return
    require(len(cores) >= 2 and ram >= 4096 and os.uname().machine == "x86_64",
            "Minimum : 2 cœurs, 4 Gio, x86-64.", "Requires 2 cores, 4 GiB, x86-64.")
    require(target in devices, "Disque exclu ou occupé.", "Excluded or busy disk.")
    disk = devices[target]
    seqfile = Path("/sys/class/block") / disk["name"] / "diskseq"
    seq = seqfile.read_text().strip()
    source = SLOT / "boot"
    manifest = remote.manifest if remote else json.loads((SLOT / "manifest.json").read_text())
    require(set(manifest.get("sha256", {})) == set(FILES), "Manifeste incomplet", "Incomplete manifest")
    length = sum(remote.sizes.values()) if remote else sum((source / n).stat().st_size for n in FILES)
    size = length // MIB * 2 + 100
    require(disk["size"] // MIB >= 2*size + SWAP_MIB + 2560,
            "Espace insuffisant pour le système et 16 Gio de swap",
            "Not enough space for system and 16 GiB swap")
    if remote:
        remote.preflight()
    else:
        for n in FILES:
            require(digest(source / n) == manifest["sha256"][n], "Source invalide", "Invalid source")
    print(json.dumps(disk, indent=2))
    network = network_snapshot() if not remote else {}
    token = f"ERASE {target} {seq}"
    require(input(tr("EFFACEMENT TOTAL. Recopiez : ", "ERASE ALL. Type: ") + token + "\n> ") == token,
            "Annulé.", "Cancelled.")
    with open(target, "rb") as handle:
        require(disk == candidates().get(target) and seq == seqfile.read_text().strip()
                and os.fstat(handle.fileno()).st_rdev == os.stat(target).st_rdev,
                "Disque modifié", "Disk changed")
        options = ["sgdisk", "--clear", "--disk-guid=R"]
        for i, (label, length, code) in enumerate(zip(LABELS, (2, 128, size, size, 256, 0),
                                                        ("ef02", "ef00", "8300", "8300", "8300", "8300")), 1):
            end = f"+{length}M" if length else "0"
            options += ["-n", f"{i}:0:{end}", "-t", f"{i}:{code}", "-c", f"{i}:{label}"]
        fd = handle.fileno()
        run(*options, f"/proc/self/fd/{fd}", pass_fds=(fd,))
    # sgdisk already requested BLKRRPART. Wait for the actual six devices;
    # a second simultaneous probe can collide with eudev.
    table = json.loads(output("sfdisk", "--json", target))["partitiontable"]
    parts = {p["name"]: {"path": p["node"], "partuuid": p["uuid"].lower()}
             for p in table["partitions"]}
    require(table["label"] == "gpt" and set(parts) == set(LABELS), "GPT non détectée", "GPT not detected")
    for _ in range(30):
        if not remote:
            run("udevadm", "settle", "--timeout=5")
        if all(Path(p["path"]).is_block_device() for p in parts.values()):
            break
        time.sleep(.2)
    require(all(Path(p["path"]).is_block_device() for p in parts.values()) and seq == seqfile.read_text().strip(),
            "GPT non détectée", "GPT not detected")
    grub = Path("/etc/aios/grub.template").read_text()
    for label in LABELS[1:]:
        dev = parts[label]["path"]
        require(seq == seqfile.read_text().strip() and
                output("blkid", "-p", "-s", "PART_ENTRY_UUID", "-o", "value", dev)
                == parts[label]["partuuid"], "Disque modifié", "Disk changed")
        grub = grub.replace(label + "_PARTUUID", parts[label]["partuuid"])
        if label == "ESP":
            run("mkfs.vfat", "-F", "32", "-n", "AIOS_ESP", dev)
            continue
        run("mkfs.ext4", "-q", "-L", "AIOS_" + label, dev)
        if label == "DATA":
            with mount(dev) as folder:
                provision(folder)
        if label == "CFG":
            with mount(dev) as folder:
                provision_cfg(folder, network)
        if label.startswith("SYS"):
            uid = output("blkid", "-c", "/dev/null", "-s", "UUID", "-o", "value", dev)
            grub = grub.replace(label + "_FS_UUID", uid)
            with mount(dev) as folder:
                if remote and label == "SYS_B":
                    with mount(parts["SYS_A"]["path"], readonly=True) as first:
                        write_slot(folder, first / "boot", dict(manifest, slot="B"))
                else:
                    write_slot(folder, source, dict(manifest, slot=label[-1]),
                               fetch=remote.fetch if remote else None)
    with mount(parts["ESP"]["path"], "vfat") as esp:
        for platform in ("i386-pc", "x86_64-efi"):
            require(seqfile.read_text().strip() == seq, "Disque modifié", "Disk changed")
            opts = ["--target=" + platform, "--directory=/lib/grub/" + platform,
                    "--boot-directory=" + str(esp / "boot"), "--recheck"]
            if platform == "x86_64-efi":
                opts += ["--efi-directory=" + str(esp), "--removable", "--no-nvram"]
            run("grub-install", *opts, target)
        config = esp / "boot/grub/grub.cfg"
        config.write_text(grub)
        run("grub-script-check", config)
        run("grub-editenv", esp / "boot/grub/grubenv", "create")
        require((esp / "EFI/BOOT/BOOTX64.EFI").exists(), "EFI absent", "EFI missing")
        # Memtest86+ (H13): the reference image bundles it on the ESP; a fresh
        # install copies it from the running rootfs when present.
        memtest = Path("/usr/lib/aios/mt86plus")
        if memtest.is_file():
            shutil.copyfile(memtest, esp / "boot/mt86plus")
    run("sgdisk", "--verify", target)
    print(tr("Installation terminée. Retirez le support de démarrage.",
             "Installed. Remove the boot medium."))


def verify_release(folder):
    require(TRUST.is_file(), "Clé de confiance absente", "Missing trusted key")
    payload = (folder / "manifest.json").read_bytes()
    signature = (folder / "manifest.json.sig").read_text()
    with tempfile.TemporaryDirectory(dir=RUN) as tmp:
        sig = Path(tmp) / "signature"
        sig.write_text(signature)
        run("ssh-keygen", "-Y", "verify", "-f", TRUST, "-I", "aios", "-n", "aios-release",
            "-s", sig, input=payload)
    manifest = json.loads(payload)
    require(manifest.get("platform") == "aios-x86_64" and
            set(manifest.get("sha256", {})) == set(FILES), "Manifeste invalide", "Invalid manifest")
    for name in FILES:
        file = folder / name
        require(file.is_file() and not file.is_symlink() and digest(file) == manifest["sha256"][name],
                "Archive invalide", "Invalid bundle")
    return manifest, signature


def storage(cmd, action, args):
    root()
    if cmd == "install-os":
        return install(action)
    mounted(CFG.parent)
    if action == "trust":
        require(len(args) == 1 and not TRUST.exists(), "Clé déjà installée ou absente.", "Key exists or missing.")
        key = Path(args[0]).read_text().strip()
        require(key.startswith("ssh-ed25519 ") and "\n" not in key, "Clé Ed25519 requise", "Ed25519 key required")
        from common import confirm
        run("ssh-keygen", "-lf", Path(args[0]).absolute())
        confirm(tr("Faire confiance à cette clé de publication ?", "Trust this release key?"))
        save(TRUST, "aios " + key + "\n")
        return
    active, _, parts = running()
    other = "B" if active == "A" else "A"
    inactive = parts["SYS_" + other]
    with mount(parts["ESP"]["path"], "vfat") as esp:
        env = esp / "boot/grub/grubenv"
        if not env.exists():
            run("grub-editenv", env, "create")
        state = dict(line.split("=", 1) for line in output("grub-editenv", env, "list").splitlines())
        stable = "B" if state.get("aios_active") == "1" else "A"
        print(f"slot={active} stable={stable} trial={state.get('aios_once') or '-'}")
        if action in ("", "status"):
            return
        if action == "confirm":
            mounted(Path("/data"))
            require(active != stable and (CFG / "trial").read_text() == active,
                    "Aucun essai à valider", "No trial to confirm")
            run("grub-editenv", env, "set", "aios_active=" + str("AB".index(active)), "aios_once=")
            (CFG / "trial").unlink()
            return
        require(action in ("apply", "rollback") and not any(inactive["mountpoints"] or []),
                "Voir aide update", "See help update")
        if action == "rollback" and (active != stable or state.get("aios_once")):
            run("grub-editenv", env, "set", "aios_once=")
            (CFG / "trial").unlink(missing_ok=True)
            print(tr("Retour au prochain redémarrage.", "Reverts at next restart."))
            return
        require(active == stable and not state.get("aios_once"), "Essai en cours.", "Trial pending.")
        if action == "apply":
            require(len(args) == 1, "update apply DOSSIER", "update apply DIR")
            folder = Path(args[0])
            manifest, signature = verify_release(folder)
            with mount(inactive["path"]) as dest:
                write_slot(dest, folder, manifest, signature)
        else:
            with mount(inactive["path"], readonly=True) as dest:
                if (dest / "manifest.json.sig").is_file():
                    require(TRUST.is_file(), "Clé de confiance absente", "Missing trusted key")
                    with tempfile.TemporaryDirectory(dir=RUN) as tmp:
                        sig = Path(tmp) / "signature"
                        sig.write_text((dest / "manifest.json.sig").read_text())
                        run("ssh-keygen", "-Y", "verify", "-f", TRUST, "-I", "aios",
                            "-n", "aios-release", "-s", sig,
                            input=(dest / "manifest.json").read_bytes())
                manifest = json.loads((dest / "manifest.json").read_text())
                for name in FILES:
                    require(digest(dest / "boot" / name) == manifest["sha256"][name],
                            "Slot incomplet", "Incomplete slot")
        save(CFG / "trial", other)
        run("grub-editenv", env, "set", "aios_once=" + str("AB".index(other)))
        print(tr("Essai unique. Redémarrez puis : update confirm", "One trial. Reboot then: update confirm"))
