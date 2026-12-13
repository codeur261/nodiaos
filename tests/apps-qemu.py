"""Exercise the SDK and four offline source builds on a disposable disk."""
from pathlib import Path
import shlex
import tempfile

from guest import copy_disk, guest


with tempfile.TemporaryDirectory(dir="work") as tmp:
    disk = Path(tmp) / "apps.img"
    copy_disk(disk)
    with guest(disk, "apps-full-serial.log", "--bios", port=2278) as (cmd, vm):
        def menu(*steps):
            vm.sendline(b"os")
            for label, keys in [("Choisissez", b"+" * 8 + b"\r"), *steps,
                                ("pour revenir au menu", b"\r"),
                                ("depuis les sources", b"\x1b"),
                                ("Choisissez", b"\x1b")]:
                vm.expect_exact(label.encode(), timeout=300)
                if keys:
                    vm.send(keys)
            vm.expect_exact(b"# ")

        menu(("depuis les sources", b"++++++\r"),
             ("cc OK (42)", None), ("c++ OK (42)", None))
        print("SDK: C/C++ via os OK", flush=True)
        cmd("mkdir /data/projects-test && touch /cfg/test-marker /data/models/test-marker")

        def write(name, text):
            escaped = text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
            cmd(f"printf '%b' {shlex.quote(escaped)} > /data/projects-test/{name}")

        def install(action):
            try:
                cmd(f"app {action}", "Installé", timeout=300)
            except AssertionError:
                cmd("tail -n 60 /data/logs/apps/*.log")
                raise

        write("Makefile", """all:
\ttest "$$(id -un)" = builder
\ttest ! -e /cfg/test-marker
\ttest ! -e /data/models/test-marker
\ttest ! -e /sys/class/net/eth0 || ! grep -q eth0 /proc/net/dev
install:
\tcp result "$(DESTDIR)/result"
""")
        write("result", "first")
        menu(("depuis les sources", b"\r"), ("Source :", b"/data/projects-test\r"),
             ("Nom de l", b"demo\r"), ("Installé :", None))
        cmd("cat /data/apps/demo/current/result", "first")
        write("result", "second")
        install("update demo")
        cmd("cat /data/apps/demo/current/result", "second")
        cmd("app rollback demo")
        cmd("cat /data/apps/demo/current/result", "first")
        write("Makefile", "all:\n\tfalse\n")
        cmd("app update demo", "Compilation échouée", ok=False)
        cmd("cat /data/apps/demo/current/result", "first")
        cmd("app remove demo && test ! -e /data/apps/demo")
        write("CMakeLists.txt", """cmake_minimum_required(VERSION 3.15)
project(check C)
add_executable(hello hello.c)
install(TARGETS hello DESTINATION bin)
""")
        write("hello.c", '#include <stdio.h>\nint main(void){puts("SDK-CMake-OK");}\n')
        install("install /data/projects-test check")
        cmd("/data/apps/check/current/bin/hello", "SDK-CMake-OK")
        cmd("cd /data/projects-test && rm CMakeLists.txt Makefile hello.c result")
        write("setup.py", 'from setuptools import setup\nsetup(name="iaosfixture",version="1.0",py_modules=["iaosfixture"],entry_points={"console_scripts":["fixture=iaosfixture:main"]})\n')
        write("iaosfixture.py", 'def main():\n    print("SDK-Python-OK")\n')
        install("install /data/projects-test pycheck")
        cmd("cd / && app run pycheck", "SDK-Python-OK")
        cmd("rm /data/projects-test/setup.py /data/projects-test/iaosfixture.py")
        write("package.json", '{"name":"iaosfixture","version":"1.0.0","private":true}\n')
        write("index.js", 'console.log("SDK-Node-OK");\n')
        write("service", """#!/bin/sh
set -eu
test "$(id -u)" != 0
test ! -e /cfg/test-marker
test ! -e /data/models/test-marker
if [ ! -f /tmp/iaos-service-retry ]; then
    touch /tmp/iaos-service-retry
    exit 1
fi
touch /tmp/iaos-service-ready
exec sleep 120
""")
        cmd("chmod +x /data/projects-test/service")
        install("install /data/projects-test nodecheck")
        cmd("node /data/apps/nodecheck/current/index.js", "SDK-Node-OK")
        def service(keys, expected):
            menu(("depuis les sources", b"++++++++\r"),
                 ("Nom de l", b"nodecheck\r"),
                 ("Service jusqu", keys), (expected, None))

        service(b"+\r", "Supervision lancée")
        cmd("for i in $(seq 1 30); do test ! -e /tmp/iaos-service-ready || break; sleep 1; done; test -e /tmp/iaos-service-ready")
        service(b"\r", "nodecheck ON")
        cmd("app remove nodecheck", ok=False)
        service(b"++\r", "Service arrêté")
        cmd("app service nodecheck status", "OFF")
        menu(("depuis les sources", b"+++++++\r"),
             ("Nom de l", b"check\r"), ("SDK-CMake-OK", None))
        cmd("app --en help", "up to two retries")
        write("service", "#!/bin/sh\nexit 12\n")
        install("install /data/projects-test broken")
        cmd("app service broken start", "Sortie 12", ok=False)
        status = cmd("app service broken status", "broken OFF")
        assert "Sortie 12, relances: 2" in status
    with guest(disk, "apps-full-serial.log", "--uefi", port=2278) as (cmd, vm):
        cmd("/data/apps/check/current/bin/hello", "SDK-CMake-OK")
        cmd("app run pycheck", "SDK-Python-OK")
        cmd("app run nodecheck", "SDK-Node-OK")
