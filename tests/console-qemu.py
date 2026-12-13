"""Run from project root with python3 and pexpect. Never write to the release disk."""
from pathlib import Path
import hashlib
import shlex
import subprocess
import sys
import tempfile

import pexpect


def check(mode):
    port = {"bios": "2252", "uefi": "2253"}[mode]
    with tempfile.TemporaryDirectory(dir="work") as tmp, open(
        f"logs/console-{mode}.log", "wb"
    ) as log:
        disk = Path(tmp) / "test.img"
        subprocess.run(["cp", "--reflink=auto", "--sparse=always", "images/aios.img", disk],
                       check=True)
        with disk.open("rb") as image:
            digest = hashlib.file_digest(image, "sha256").hexdigest()
        assert digest == Path("images/aios.img.sha256").read_text().split()[0]
        args = ["--" + mode, "--disk", str(disk), "--ssh-port", port]
        print(mode, digest, "scripts/run-qemu.sh", shlex.join(args), flush=True)
        log.write(f"SHA256 {digest}\nscripts/run-qemu.sh {shlex.join(args)}\n".encode())
        vm = pexpect.spawn("scripts/run-qemu.sh", args, timeout=90)
        vm.logfile_read = log

        def command(text, expected):
            vm.sendline(text.encode())
            vm.expect_exact(expected.encode(), timeout=12)
            vm.expect_exact(b"# ", timeout=12)

        try:
            vm.expect_exact(b"\x1b[1;31m")
            vm.expect_exact(b"Nodia Studio")
            vm.expect_exact(b"Guide local")
            vm.expect_exact(b"\x1b[1;31m\\(=)/\x1b[0m", timeout=5)
            vm.expect_exact(b"# ")
            command("help", "AIDE HORS LIGNE")
            command("ai start", "Aucun modèle actif")
            command("doctor", "[OK] llama-server")
            command("lang en", "English saved")
            command("help", "OFFLINE HELP")
            command("lang fr", "Français enregistré")
            vm.sendline(b"menu")
            vm.expect_exact(b"Choisissez", timeout=15)
            vm.send(b"\033")
            vm.expect_exact(b"# ", timeout=12)
            command("echo GGUF-test >/run/test.gguf; model import /run/test.gguf", "GGUF tronqué")
            command("model list", "Aucun modèle actif")
            command("os help", "Administration locale")
            command("model search lfm", "LFM2.5-350M-Q4_0.gguf")
            command("net ip", "127.0.0.1/8")
            command("ai set context 0", "Plage")
            vm.sendline(b"poweroff -f")
            vm.expect(pexpect.EOF, timeout=20)
            print(mode, "OK")
        finally:
            vm.close(force=True)


check(sys.argv[1])
