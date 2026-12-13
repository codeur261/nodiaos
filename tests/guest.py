"""QEMU serial driver for disposable copies of IAOs disks (requires pexpect)."""
import contextlib
from pathlib import Path
import hashlib
import subprocess
import pexpect


def copy_disk(dest):
    subprocess.run(["cp", "--reflink=auto", "--sparse=always", "images/aios.img", dest], check=True)


@contextlib.contextmanager
def guest(disk, log, *options, port=2270, safe=False):
    with open(Path("logs") / log, "ab") as f:
        with Path(disk).open("rb") as image:
            checksum = hashlib.file_digest(image, "sha256").hexdigest()
        f.write(f"\n--- QEMU {options} disk sha256={checksum} ---\n".encode())
        vm = pexpect.spawn("scripts/run-qemu.sh", ["--disk", str(disk), "--ssh-port", str(port),
                                                  *map(str, options)], timeout=180)
        vm.logfile_read = f

        def command(line, expected=None, answers=(), ok=True, timeout=180):
            vm.sendline((line + "; echo __rc=$?").encode())
            for prompt, reply in answers:
                if vm.expect_exact([prompt.encode(), b"__rc=1\r"], timeout=timeout):
                    raise AssertionError(vm.before[-900:])
                vm.sendline(reply.encode())
            vm.expect(rb"__rc=(\d+)\r", timeout=timeout)
            text = vm.before.decode(errors="replace").replace("\r", "")
            code = int(vm.match[1])
            vm.expect_exact(b"# ")
            print(line[:80], code, text[-240:], flush=True)
            if (code == 0) != ok or (expected and expected not in text):
                raise AssertionError(text[-1500:])
            return text

        try:
            if safe:
                vm.expect_exact(b"Safe mode")
                vm.expect_exact(b"executed automatically")
                vm.send(b"\x1b[B" * 3 + b"\r")
            vm.expect_exact(b"Guide local")
            vm.expect_exact(b"# ")
            yield command, vm
            vm.sendline(b"sync; poweroff -f")
            vm.expect(pexpect.EOF, timeout=30)
        finally:
            vm.close(force=True)
