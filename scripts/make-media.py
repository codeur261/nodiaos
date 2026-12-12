#!/usr/bin/env python3
"""Build USB media in regular files. Never accepts a physical target."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

parser = argparse.ArgumentParser()
parser.add_argument("kind", choices=("live", "netboot"))
kind = parser.parse_args().kind
net = kind == "netboot"
images = Path("images")
source = Path("output-cpu/images/aios")
names = ("vmlinuz", "initramfs.cpio.gz", "rootfs.squashfs")
sizes = {n: (source / n).stat().st_size for n in names}
hashes = {}
for name in names:
    with (source / name).open("rb") as stream:
        hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
manifest = dict(platform="aios-x86_64", sha256=hashes, sizes=sizes)
images.mkdir(exist_ok=True)
Path("work").mkdir(exist_ok=True)


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def sudo(*args):
    run("sudo", "-n", *args)


with tempfile.TemporaryDirectory(dir="work") as tmp:
    work = Path(tmp).resolve()
    media, mnt = work / "usb.img", work / "mnt"
    mnt.mkdir()
    esp_id, slot_id, fs_id = (str(uuid.uuid4()) for _ in range(3))
    esp_size = 72 if net else 96
    slot_size = 0 if net else sum(sizes.values()) // 1024**2 + 80
    with media.open("xb") as stream:
        stream.truncate((esp_size + slot_size + 6) * 1024**2)
    parts = ["-n", "1:2048:+2M", "-t", "1:ef02", "-n", f"2:0:+{esp_size}M",
             "-t", "2:ef00", "-u", "2:" + esp_id]
    if not net:
        parts += ["-n", "3:0:0", "-t", "3:8300", "-u", "3:" + slot_id]
    run("sgdisk", *parts, media)
    (work / "manifest.json").write_text(json.dumps(manifest, sort_keys=True))
    config = """serial --unit=0 --speed=115200
terminal_input console serial
terminal_output console serial
set timeout=5
set default=0
set menu_color_highlight=black/light-cyan
"""
    if net:
        run("scripts/mk-initramfs.sh", "output-cpu/target", work / "net.gz",
            env=dict(os.environ, NET_MANIFEST=str(work / "manifest.json")))
        for title, console, key in (("Installation reseau / Network", "tty0", "n"),
                                    ("Console serie / Serial", "ttyS0,115200", "s")):
            config += f"""menuentry 'IAOs | Nodia Studio - {title} [{key}]' --hotkey={key} {{
    linux /vmlinuz aios.live=1 aios.media={esp_id} quiet console={console}
    initrd /net.gz
}}
"""
    else:
        folder = work / "slot"
        (folder / "boot").mkdir(parents=True)
        for name in names:
            shutil.copyfile(source / name, folder / "boot" / name)
        shutil.copyfile(work / "manifest.json", folder / "manifest.json")
        for title, mode in (("Live USB / Installation", "quiet"), ("Diagnostic", "")):
            config += f"""menuentry 'IAOs | Nodia Studio - {title}' {{
    search --no-floppy --fs-uuid --set=root {fs_id}
    linux ($root)/boot/vmlinuz root=PARTUUID={slot_id} aios.slot=LIVE aios.live=1 {mode} console=tty0 console=ttyS0,115200
    initrd ($root)/boot/initramfs.cpio.gz
}}
"""
    (work / "grub.cfg").write_text(config)
    run("grub-script-check", work / "grub.cfg")
    loop = subprocess.check_output(["sudo", "-n", "losetup", "-f", "--show", "-P", media], text=True).strip()
    try:
        sudo("mkfs.vfat", "-F", "32", loop + "p2")
        sudo("mount", loop + "p2", mnt)
        try:
            for platform in ("i386-pc", "x86_64-efi"):
                opts = ["--target=" + platform, "--boot-directory=" + str(mnt / "boot"), "--recheck"]
                if platform == "x86_64-efi":
                    opts += ["--efi-directory=" + str(mnt), "--removable", "--no-nvram"]
                sudo("grub-install", *opts, loop)
            sudo("cp", work / "grub.cfg", mnt / "boot/grub/grub.cfg")
            if net:
                sudo("cp", source / "vmlinuz", work / "net.gz", mnt)
        finally:
            sudo("umount", mnt)
    finally:
        sudo("losetup", "-d", loop)
    sudo("udevadm", "settle", "--timeout=15")
    if subprocess.check_output(["sudo", "-n", "losetup", "-j", media]):
        raise RuntimeError("Image still attached")
    if not net:
        # Populate ext4 only after detach, outside the desktop automounter.
        table = json.loads(subprocess.check_output(["sfdisk", "--json", media]))["partitiontable"]
        part = table["partitions"][2]
        offset = part["start"] * table["sectorsize"]
        blocks = part["size"] * table["sectorsize"] // 4096
        run("mkfs.ext4", "-q", "-F", "-b", "4096", "-E", f"offset={offset},nodiscard",
            "-U", fs_id, "-d", folder, media, str(blocks))
    run("sgdisk", "--verify", media)
    if net:
        staging = images / f".netinstall.tmp.{os.getpid()}"
        staging.mkdir(exist_ok=True)
        for name in names:
            shutil.copyfile(source / name, staging / name)
        shutil.copyfile(work / "manifest.json", staging / "manifest.json")
        publish = images / "netinstall"
        old = images / f".netinstall.old.{os.getpid()}"
        if publish.exists():
            publish.rename(old)
        staging.rename(publish)
        if old.exists():
            shutil.rmtree(old)
    dest = images / f"aios-{kind}.img"
    media.replace(dest)
    with open(str(dest) + ".sha256", "w") as out:
        run("sha256sum", dest, stdout=out)
    print(dest, dest.stat().st_size // 1024**2, "MiB")
