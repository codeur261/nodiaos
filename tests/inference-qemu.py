"""Opt-in online test. Download only stories260K (1,185,376 bytes) inside the guest."""
import re
import tempfile
from pathlib import Path
from guest import copy_disk, guest

with tempfile.TemporaryDirectory(dir="work") as folder:
    disk = Path(folder) / "cpu.img"
    copy_disk(disk)
    with guest(disk, "inference-qemu.log", "--bios", "--api-port", "18081", port=2271) as (cmd, vm):
        flags = cmd("grep -m1 '^flags' /proc/cpuinfo")
        assert not re.search(r"\b(avx2?|sse4_2)\b", flags)
        cmd("pkg installed")
        cmd("os cpu", "sse2")
        cmd("os net", "127.0.0.1")
        cmd("wifi status", "Aucune carte")
        cmd("os monitor once", "MiB")
        cmd("ai set threads 1")
        cmd("model pull tiny", "SHA256 OK", [("[oui/non]", "oui")])
        cmd("model verify tiny", "SHA256 OK")
        cmd("ai use tiny", "HTTP OK")
        cmd("model rm tiny", "Modèle actif", ok=False)
        cmd("ai status", '"status":"ok"')
        cmd("api test Once", "tokens: 8")
        cmd("ai start", "déjà actif", ok=False)
        cmd("ps | grep llama-server", "aios")
        cmd("cat /sys/fs/cgroup/nodia/memory.max")
        cmd("ai stop")
        cmd("ai ask Once", "upon a time")
        cmd("ai bench", "llama")
        cmd("api lan", "HTTP OK", [("[oui/non]", "oui")])
        cmd("api test Once", "tokens: 8")
        # Verify external access without writing the temporary guest's key into logs.
        import http.client
        log = vm.logfile_read
        vm.logfile_read = None
        try:
            vm.sendline(b"api key")
            vm.expect(rb"([0-9a-f]{64})\r")
            token = vm.match[1].decode()
            vm.expect_exact(b"# ")
        finally:
            vm.logfile_read = log
        for headers, expected in [({}, 401), ({"Authorization": "Bearer " + token}, 200)]:
            con = http.client.HTTPConnection("127.0.0.1", 18081, timeout=30)
            con.request("POST", "/completion", '{"prompt":"Once","n_predict":2}',
                        {**headers, "Content-Type": "application/json"})
            response = con.getresponse()
            body = response.read()
            con.close()
            print("LAN HTTP", response.status, flush=True)
            assert response.status == expected
            if expected == 200:
                assert b'"tokens_predicted":2' in body
        cmd("api local", "HTTP OK")
        fingerprint = cmd("sshctl fingerprint").split("SHA256:")[1].split()[0]
    with guest(disk, "inference-qemu.log", "--uefi", port=2271) as (cmd, vm):
        cmd("sshctl fingerprint", fingerprint)
        cmd("ai config", "threads      1")
        cmd("ai status", '"status":"ok"')
        cmd("api test Once", "tokens: 8")
        cmd("ai stop")
    # The same disk still has a selected, bootable model. The GRUB safe
    # entry should suppress autostart where the previous normal boot did not.
    with guest(disk, "inference-qemu.log", "--bios", port=2271, safe=True) as (cmd, vm):
        cmd("cat /proc/cmdline", "nomodeset aios.safe=1")
        cmd("test -f /run/aios-safe && test -s /data/models/current.gguf && ! pidof llama-server")
        cmd("doctor", "[OK] /cfg")
