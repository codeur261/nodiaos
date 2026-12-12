"""Exercise disk exclusion, explicit confirmation and BIOS/UEFI on the installed disk."""
from pathlib import Path
import tempfile
from guest import copy_disk, guest

with tempfile.TemporaryDirectory(dir="work") as folder:
    live = Path(folder) / "live.img"
    target = Path(folder) / "blank.img"
    copy_disk(live)
    with target.open("xb") as out:
        out.truncate(24 * 1024**3)
    with guest(live, "install-qemu.log", "--test-disk", target, "--ram", "4608") as (cmd, vm):
        cmd("update status", "slot=A stable=A")
        cmd("os install", "/dev/vdb")
        cmd("install-os /dev/vda", "exclu", ok=False)
        cmd("install-os /dev/vdb", "Annulé", [("Recopiez", "non")], ok=False)
        vm.sendline(b"install-os /dev/vdb")
        vm.expect(rb"ERASE /dev/vdb (\d+)")
        vm.sendline(b"ERASE /dev/vdb " + vm.match[1])
        vm.expect_exact(b"# ", timeout=900)
        result = vm.before.decode(errors="replace")
        print(result[-1100:], flush=True)
        assert "Installation terminée" in result
    for mode in ("--bios", "--uefi"):
        with guest(target, "install-qemu.log", mode) as (cmd, vm):
            cmd("update status", "slot=A stable=A")
            cmd("doctor", "[OK] /data")
            cmd("cat /proc/swaps", "/data/.aios-swap")
            if mode == "--bios":
                cmd("ai set context 1024")
            else:
                cmd("ai config", "1024")
