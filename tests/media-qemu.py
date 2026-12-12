"""Boot an actual read-only USB device; the only writable disk is disposable."""
from pathlib import Path
import sys
import tempfile
import pexpect
from guest import guest

kind = sys.argv[1]
assert kind in ("live", "netboot")
net = kind == "netboot"
mode = sys.argv[2] if len(sys.argv) > 2 else "bios"
port = 2274 if net else 2275
with tempfile.TemporaryDirectory(dir="work") as folder:
    target = Path(folder) / "blank.img"
    with target.open("xb") as out:
        out.truncate(24 * 1024**3)
    logfile = f"media-{kind}-{mode}.log"
    with open("logs/" + logfile, "wb") as log:
        log.write(Path(f"images/aios-{kind}.img.sha256").read_bytes())
        vm = pexpect.spawn("scripts/run-qemu.sh", ["--disk", f"images/aios-{kind}.img",
            "--" + mode, "--usb", "--test-disk", str(target), "--ssh-port", str(port),
            "--ram", "4096"], timeout=180)
        vm.logfile_read = log

        def expect(pattern, timeout=180):
            idx = vm.expect([pattern, rb"Kernel panic", rb"Traceback", rb"IAOs: [^\r\n]+\r", rb"recovery shell",
                             rb"Minimum :", rb"__rc=1", pexpect.EOF], timeout=timeout)
            if idx:
                raise RuntimeError(str(vm.before[-600:]) + str(vm.after) + str(vm.buffer[:500]))

        try:
            if net:
                expect(b"Nodia Studio")
                vm.send(b"s")
                expect(b"Server IPv4")
                vm.sendline(b"127.0.0.1")
                vm.expect_exact(b"Connection refused", timeout=45)
                assert target.stat().st_blocks == 0
                expect(b"Server IPv4")
                vm.sendline(b"10.0.2.2")
                expect(b"HTTP OK")
                expect(b"Disque cible")
                assert b"/dev/vda" in vm.before and b"/dev/sda" not in vm.before
                vm.sendline(b"/dev/vda")
            else:
                expect(b"LIVE USB")
                expect(b"# ")
                vm.sendline(b"cat /proc/mounts; os install; echo __rc=$?")
                expect(b"__rc=0")
                assert b"tmpfs /cfg tmpfs" in vm.before and b"tmpfs /data tmpfs" in vm.before
                assert b"/dev/vda" in vm.before
                assert target.stat().st_blocks == 0
                vm.sendline(b"install-os /dev/vda")
            expect(rb"ERASE /dev/vda (\d+)\r", 400)
            vm.sendline(b"ERASE /dev/vda " + vm.match[1])
            expect("Installation terminée".encode(), 900)
            print("Installed:", kind, mode, flush=True)
            if net:
                expect(b"Server IPv4")
                vm.sendline(b"off")
            else:
                expect(b"# ")
                vm.sendline(b"sync; poweroff -f")
            vm.expect(pexpect.EOF, timeout=30)
        finally:
            vm.close(force=True)
    for boot in ("--bios", "--uefi"):
        with guest(target, logfile, boot, port=port) as (cmd, vm):
            cmd("update status", "slot=A stable=A")
            cmd("doctor", "[OK] /data")
            cmd("cat /proc/swaps", "/data/.aios-swap")
            cmd('python3 -I -c \'import os;s=os.stat("/data/.aios-swap");print(s.st_size,oct(s.st_mode&511))\'',
                "17179869184 0o600")
