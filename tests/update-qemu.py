"""Verify signature rejection, staged trial, return to A, and explicit B confirmation."""
import subprocess
from pathlib import Path
import tempfile
from guest import copy_disk, guest

with tempfile.TemporaryDirectory(dir="work") as folder:
    root = Path(folder)
    disk, media = root / "system.img", root / "release.img"
    key, release = root / "test", root / "bundle"
    copy_disk(disk)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
    subprocess.run(["python3", "scripts/sign-update.py", key, release], check=True)
    (release / "key.pub").write_bytes(key.with_suffix(".pub").read_bytes())
    with media.open("xb") as out:
        out.truncate(384 * 1024**2)
    subprocess.run(["mkfs.ext4", "-q", "-d", release, media], check=True)

    def boot(mode):
        return guest(disk, "update-qemu.log", mode, "--test-disk", media, port=2272)

    with boot("--bios") as (cmd, vm):
        cmd("mkdir /run/release; mount /dev/vdb /run/release")
        cmd("update trust /run/release/key.pub", answers=[("[oui/non]", "oui")])
        cmd("echo ' ' >>/run/release/manifest.json")
        cmd("update apply /run/release", ok=False)
        cmd("update status", "slot=A stable=A trial=-")
        cmd("truncate -s -2 /run/release/manifest.json")
        cmd("update apply /run/release", "Essai unique", timeout=900)
        cmd("update status", "trial=1")
        cmd("umount /run/release")
    with boot("--bios") as (cmd, vm):
        cmd("update status", "slot=B stable=A trial=-")
    with boot("--uefi") as (cmd, vm):
        cmd("update status", "slot=A stable=A trial=-")
        cmd("update rollback", "Essai unique", timeout=600)
    with boot("--uefi") as (cmd, vm):
        cmd("update status", "slot=B stable=A trial=-")
        cmd("update confirm")
    with boot("--bios") as (cmd, vm):
        cmd("update status", "slot=B stable=B trial=-")
