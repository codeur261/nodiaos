import os
from pathlib import Path
import shutil
import subprocess
import time
from common import DATA, mounted, output, require, root, run, save, tr

USAGE = {
    "os": ("Administration locale : os ouvre le menu.", "Local administration: os opens the menu.",
           "os info | status | config | doctor | monitor | logs | lang fr|en\n"
           "os cpu | gpu | ram | disk | usb | net | ip | wifi | ssh | dev\n"
           "os ai | models | api | services | pkg | install | update | reboot | off"),
    "net": ("Réseau : appliquer et mémoriser", "Network: apply and save",
            "net status | ip | dns | route | usage | test | dhcp IFACE\n"
            "net static IFACE 192.168.1.25/24 192.168.1.1 192.168.1.1"),
    "wifi": ("Wi-Fi personnel WPA2 : mot de passe demandé", "WPA2 personal: password prompted",
             "wifi list | scan | status | connect SSID | disconnect | forget"),
    "pkg": ("Paquets locaux ou dépôt HTTPS signé", "Local packages or signed HTTPS repository",
            "pkg installed | list | update | install ./app.ipk | remove NAME"),
    "api": ("Serveur local llama.cpp", "Local llama.cpp server",
            "api lan | local | key | start | stop | restart | status | test | models | ask \"Once\""),
    "engine": ("Moteur CPU llama.cpp", "llama.cpp CPU engine",
               "engine version | config | start | stop | status | bench | logs"),
    "monitor": ("Actualisation toutes les 2 s, Ctrl+C pour quitter", "Refresh every 2s, Ctrl+C to quit",
                "monitor | monitor once"),
    "sshctl": ("SSH par clé publique uniquement", "SSH by public key only",
               "sshctl status | fingerprint | keys | import FILE.pub | start | stop | restart"),
    "services": ("Services locaux", "Local services", "services list | status | start|stop|restart ai|ssh"),
    "logs": ("Journaux", "Logs", "logs boot | ai | kernel"),
    "usb": ("Support amovible en lecture seule", "Read-only removable media",
            "usb list | mount /dev/sdb1 | eject   (/run/usb)"),
    "disk": ("Stockage", "Storage", "disk list | usage"),
    "dev": ("Outils disponibles et projets persistants", "Available tools and persistent projects",
            "dev status | new python|node|cpp NAME"),
    "install-os": ("Installation sur un disque vide ou à effacer", "Install to a blank or erasable disk",
                   "install-os list | install-os /dev/vdb"),
    "update": ("Mise à jour signée et démarrage unique", "Signed update and one-time trial",
               "update status | trust FILE.pub | apply DIR | confirm | rollback"),
}


def help_for(cmd):
    if cmd in ("hardware", "cpu", "gpu", "ram"):
        print(cmd, tr(": diagnostic matériel", ": hardware diagnostics"))
        return
    require(cmd in USAGE, "Commande inconnue : aide", "Unknown command: help")
    fr, en, usage = USAGE[cmd]
    print(tr(fr, en), usage, sep="\n")


def ssh(action, args):
    base = Path("/cfg/ssh")
    keys = base / "authorized_keys"
    if action in ("", "status", "fingerprint"):
        run("ssh-keygen", "-lf", base / "ssh_host_ed25519_key.pub")
        if action != "fingerprint":
            print("sshd:", "ON" if subprocess.call(["pidof", "sshd"], stdout=subprocess.DEVNULL) == 0 else "OFF")
        return
    if action == "keys":
        print(keys.read_text() if keys.exists() else "-")
        return
    root()
    mounted(Path("/cfg"))
    if action == "import":
        require(len(args) == 1, "Voir aide sshctl", "See help sshctl")
        key = Path(args[0]).read_text().strip()
        require("\n" not in key and key.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-sha2-")),
                "Clé publique attendue.", "Expected public key.")
        run("ssh-keygen", "-lf", Path(args[0]).absolute())
        old = keys.read_text().splitlines() if keys.exists() else []
        if key not in old:
            save(keys, "\n".join(old + [key]) + "\n", 0o644)
        return
    require(action in ("start", "stop", "restart"), "Voir aide sshctl", "See help sshctl")
    pid = Path("/run/sshd.pid")
    if action != "start" and pid.exists():
        number = int(pid.read_text())
        require(number > 1 and os.readlink(f"/proc/{number}/exe") == "/usr/sbin/sshd",
                "PID SSH invalide", "Invalid SSH PID")
        os.kill(number, 15)
        for _ in range(30):
            if not pid.exists():
                break
            time.sleep(.1)
    if action != "stop" and not pid.exists():
        run("/usr/sbin/sshd", "-t")
        run("/etc/init.d/S50sshd", "start")


def monitor(once):
    from engine import GROUP, members
    while True:
        if not once:
            print("\033[H\033[2J", end="")
        print("IAOs / Nodia Studio", time.strftime("%H:%M:%S"), " | Ctrl+C")
        print("CPU:", os.cpu_count(), " | load:", *[round(x, 2) for x in os.getloadavg()])
        print("RAM:", "   ".join(x for x in Path("/proc/meminfo").read_text().splitlines()
                               if x.startswith(("MemTotal:", "MemAvailable:"))))
        print("DATA:", shutil.disk_usage(DATA).free // 1024**2, "MiB", tr("libres", "free"))
        print("llama.cpp PID:", members() or "-")
        if (GROUP / "memory.current").exists():
            print("AI:", (GROUP / "memory.current").read_text().strip(), "/",
                  (GROUP / "memory.max").read_text().strip(), "B")
        print(Path("/proc/net/dev").read_text(), flush=True)
        if once:
            break
        time.sleep(2)


def system(cmd, action, args):
    if cmd == "ram" and action == "swap":
        from disk_swap import configure
        return configure(args)
    if cmd in ("hardware", "cpu", "gpu", "ram"):
        report = output("aios-hwdetect", tr("--fr", "--en"))
        section = {"cpu": "CPU", "gpu": "GPU / VULKAN", "ram": "MEM"}.get(cmd)
        print(report if not section else report.split("== " + section + " ==")[1].split("==")[0])
    elif cmd == "monitor":
        monitor(action == "once")
    elif cmd == "pkg":
        run("aios-pkg", "list-installed" if action in ("", "installed") else action, *args)
    elif cmd == "sshctl":
        ssh(action, args)
    elif cmd == "services":
        if action in ("", "list", "status"):
            for name in ("sshd", "llama-server", "chronyd", "wpa_supplicant", "crond"):
                on = subprocess.call(["pidof", name], stdout=subprocess.DEVNULL) == 0
                print(f"{name:20}", "ON" if on else "OFF")
        elif action in ("start", "stop", "restart") and args in (["ai"], ["ssh"]):
            if args == ["ai"]:
                from engine import launch
                launch(action, [])
            else:
                ssh(action, [])
        else:
            help_for(cmd)
    elif cmd == "logs":
        if action == "kernel":
            run("dmesg")
        elif action == "ai":
            run("ai", "logs")
        else:
            run("tail", "-n", "80", "/run/boot.log")
    elif cmd in ("disk", "usb"):
        if action in ("", "list", "info"):
            run("lsblk", "-o", "NAME,TYPE,SIZE,MODEL,FSTYPE,MOUNTPOINTS")
        elif action == "usage":
            run("df", "-h")
        elif cmd == "usb" and action == "mount" and len(args) == 1:
            root()
            dev = Path(args[0]).resolve()
            node = (Path("/sys/class/block") / dev.name).resolve()
            require(dev.parent == Path("/dev") and dev.is_block_device() and
                    any(p.name.startswith("usb") for p in node.parents),
                    "Disque USB requis.", "Expected USB disk.")
            fs = output("blkid", "-o", "value", "-s", "TYPE", dev)
            require(fs in ("ext4", "vfat"), "ext4 ou FAT requis", "ext4 or FAT required")
            base = Path("/run/usb")
            base.mkdir(exist_ok=True)
            require(not base.is_mount(), "Déjà monté.", "Already mounted.")
            opts = "ro,nosuid,nodev,noexec" + (",noload" if fs == "ext4" else "")
            run("mount", "-t", fs, "-o", opts, dev, base)
            print(base)
        elif cmd == "usb" and action == "eject":
            run("umount", "/run/usb")
        else:
            help_for(cmd)
    elif cmd == "dev":
        if action in ("", "status"):
            for tool in ("python3", "node", "npm", "git", "clang", "clang++", "make"):
                print(tool, shutil.which(tool) or "-")
            return
        templates = {"python": ("main.py", 'print("IAOs")\n'),
                     "node": ("index.js", 'console.log("IAOs");\n'),
                     "cpp": ("main.cpp", '#include <cstdio>\nint main(){puts("IAOs");}\n')}
        require(action == "new" and len(args) == 2 and args[0] in templates
                and args[1].isidentifier(), "Voir aide dev", "See help dev")
        mounted(DATA)
        folder = DATA / "projects" / args[1]
        folder.mkdir(parents=True)
        filename, content = templates[args[0]]
        (folder / filename).write_text(content)
        print(folder / filename)
    else:
        raise ValueError(tr("Commande inconnue : aide os", "Unknown command: help os"))
