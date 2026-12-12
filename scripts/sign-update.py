"""Create an offline, signed AIOS release directory outside the system image."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("key", type=Path, help="private Ed25519 release key outside the image")
parser.add_argument("destination", type=Path, help="new empty release directory")
parser.add_argument("--source", type=Path, default=Path("output-cpu/images/aios"))
args = parser.parse_args()
args.destination.mkdir()
hashes = {}
for name in ("vmlinuz", "initramfs.cpio.gz", "rootfs.squashfs"):
    dest = args.destination / name
    shutil.copyfile(args.source / name, dest)
    with dest.open("rb") as f:
        hashes[name] = hashlib.file_digest(f, "sha256").hexdigest()
manifest = args.destination / "manifest.json"
manifest.write_text(json.dumps({"platform": "aios-x86_64", "sha256": hashes}, sort_keys=True))
subprocess.run(["ssh-keygen", "-Y", "sign", "-f", args.key, "-n", "aios-release", manifest], check=True)
