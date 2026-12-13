"""Boot an actual read-only USB device; the only writable disk is disposable."""
from pathlib import Path
import hashlib
import shlex
import subprocess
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
    key = Path(folder) / "test-admin"
    if not net:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "live-test",
                        "-f", key], check=True)

    def ssh_admin(hosts):
        policy = "yes" if hosts.exists() else "accept-new"
        result = subprocess.run(["ssh", "-F", "/dev/null", "-i", key, "-p", str(port),
                                 "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                                 "-o", "ConnectTimeout=20", "-o", f"UserKnownHostsFile={hosts}",
                                 "-o", "GlobalKnownHostsFile=/dev/null", "-o", "HashKnownHosts=no",
                                 "-o", f"StrictHostKeyChecking={policy}", "admin@127.0.0.1", "id -un"],
                                check=True, timeout=45, stdout=subprocess.PIPE)
        assert result.stdout.strip() == b"admin"
        print("SSH admin OK:", hosts.name, policy, flush=True)
    with target.open("xb") as out:
        out.truncate(24 * 1024**3)
    logfile = f"media-{kind}-{mode}.log"
    with open("logs/" + logfile, "wb") as log:
        image = Path(f"images/aios-{kind}.img")
        with image.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        assert digest == Path(str(image) + ".sha256").read_text().split()[0]
        args = ["--disk", str(image),
            "--" + mode, "--usb", "--test-disk", str(target), "--ssh-port", str(port),
            "--ram", "4096"]
        log.write(f"{digest}  {image}\nscripts/run-qemu.sh {shlex.join(args)}\n".encode())
        vm = pexpect.spawn("scripts/run-qemu.sh", args, timeout=180)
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
                vm.sendline(b"net hostname iaos-live-test && wifi open QA-Offline && echo __saved=$?")
                expect(b"__saved=0")
                # Mock profiles only. Generate the password inside the VM; never print it.
                vm.sendline(b"python3 -I -c 'import sys,secrets;sys.path.insert(0,\"/usr/lib/nodia\");"
                            b"import network as n; pw=secrets.token_hex(12);"
                            b"n.save_wifi(dict(ssid=\"WPA-test\",security=\"personal\",password=pw));"
                            b"n.save_wifi(dict(ssid=\"EAP-test\",security=\"enterprise\",eap=\"PEAP\","
                            b"domain=\"test.invalid\",identity=\"qa\",password=pw,"
                            b"ca=n.cert(\"/etc/ssl/certs/ca-certificates.crt\",\"CA\")))'; echo __rc=$?")
                expect(b"__rc=0")
                vm.sendline(b"sshctl paste; echo __rc=$?")
                expect("Clé publique :".encode())
                vm.sendline(key.with_suffix(".pub").read_bytes().strip())
                expect(b"__rc=0")
                ssh_admin(Path(folder) / "live-host")
                if mode == "bios":
                    vm.sendline(b"os")
                    expect(b"Choisissez")
                    vm.send(b"++\r")
                    expect(b"/dev/vda")
                    vm.send(b"\r")
                    expect(b"Disque cible")
                    vm.sendline(b"/dev/vda")
                else:
                    vm.sendline(b"install-os /dev/vda")
                expect(b"Copier les profils Wi-Fi", 400)
                vm.sendline(b"oui" if mode == "bios" else b"non")
            expect(rb"ERASE /dev/vda (\d+)\r", 400)
            vm.sendline(b"ERASE /dev/vda " + vm.match[1])
            expect("Installation terminée".encode(), 900)
            print("Installed:", kind, mode, flush=True)
            if net:
                expect(b"Server IPv4")
                vm.sendline(b"off")
            else:
                if mode == "bios":
                    expect(b"pour revenir au menu")
                    vm.send(b"\r")
                    expect(b"Choisissez")
                    vm.send(b"\x1b")
                expect(b"# ")
                vm.sendline(b"sync; poweroff -f")
            vm.expect(pexpect.EOF, timeout=30)
        finally:
            vm.close(force=True)
    for boot in ("--bios", "--uefi"):
        with guest(target, logfile, boot, port=port) as (cmd, vm):
            cmd("update status", "slot=A stable=A")
            cmd("doctor", "[OK] /data")
            if not net:
                cmd("hostname", "iaos-live-test")
                hosts = Path(folder) / "installed-host"
                ssh_admin(hosts)
                assert hosts.read_bytes() != (Path(folder) / "live-host").read_bytes()
                if mode == "bios":
                    cmd("grep -q QA-Offline /cfg/aios/wifi.json && test -s /cfg/aios/wifi.conf")
                    cmd("grep -q WPA-PSK /cfg/aios/wifi.conf && grep -q WPA-EAP /cfg/aios/wifi.conf")
                    cmd("cmp /etc/ssl/certs/ca-certificates.crt /cfg/aios/wifi-certs/CA-*")
                    cmd("python3 -I -c 'import os,stat; print([stat.S_IMODE(os.stat(\"/cfg/aios/wifi.\"+s).st_mode) for s in (\"conf\",\"json\")])'",
                        "[384, 384]")  # 0600 for both files
                else:
                    cmd("test ! -e /cfg/aios/wifi.json && test ! -e /cfg/aios/wifi.conf && test ! -e /cfg/aios/wifi-certs")
                cmd("cmake --version", "cmake version")
                cmd("setpriv --help", "--reuid")
                cmd("unshare --help", "--mount")
            cmd("cat /proc/swaps", "/data/.aios-swap")
            cmd('python3 -I -c \'import os;s=os.stat("/data/.aios-swap");print(s.st_size,oct(s.st_mode&511))\'',
                "17179869184 0o600")
