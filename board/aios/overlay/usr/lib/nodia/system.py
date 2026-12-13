import os
from pathlib import Path
import shutil
import subprocess
import time
from common import CFG, DATA, mounted, output, require, root, run, save, tr

USAGE = {
    "os": ("Administration locale : os ouvre le menu.", "Local administration: os opens the menu.",
           "os info | status | config | doctor | monitor | logs | lang fr|en\n"
           "os cpu | gpu | ram | disk | usb | net | ip | wifi | ssh | dev | keyboard fr|us\n"
           "os time [status|sync] | disk health | thermal | battery | version\n"
           "os app install|list|update|rollback|remove | ai | models | api | services | pkg | install | update | reboot | off"),
    "net": ("os → Réseau et Wi-Fi : IP, nom, fuseau horaire et pare-feu. API fermée par défaut.\n"
            "Test de portail captif : sonde HTTP manuelle, puis Links sur confirmation. Q pour quitter.",
            "os → Network and Wi-Fi: IP, name, timezone and firewall. API closed by default.\n"
            "Captive portal test: manual HTTP probe, then Links after confirmation. Q to quit.",
            "net firewall | zones | timezone Europe/Paris\n"
            "net status | dns | route | test | portal | hostname NOM\n"
            "net dhcp IFACE | net static IFACE 192.168.1.25/24 192.168.1.1 1.1.1.1"),
    "wifi": ("Wi-Fi personnel, entreprise ou ouvert ; plusieurs réseaux par priorité",
             "Personal, enterprise or open Wi-Fi; multiple networks by priority",
             "wifi list | scan | status | personal SSID [hidden] | open SSID [hidden]\n"
             "wifi enterprise SSID [hidden] | connect SSID | priority SSID 0-100\n"
             "wifi adapters | adapter IFACE\n"
             "wifi country FR | disconnect | forget SSID | portal"),
    "pkg": ("Paquets locaux ou dépôt HTTPS signé", "Local packages or signed HTTPS repository",
            "pkg installed | list | update | install ./app.ipk | remove NAME"),
    "api": ("os → IA → Partage API → Discussion. Ouvrez l’adresse dans un navigateur.\n"
            "En local, laissez la clé vide. Sur le LAN, saisissez une clé API.\n"
            "HTTP en réseau de confiance uniquement. HTTPS : vérifier l’empreinte de /cfg/aios/api.crt.",
            "os → AI → API sharing → Chat. Open the address in a browser.\n"
            "Leave the key blank locally. On the LAN, enter an API key.\n"
            "HTTP on trusted networks only. HTTPS: verify the fingerprint of /cfg/aios/api.crt.",
            "api lan | https IPv4 | certificate | local | keys | key [ID] | key add | key remove ID | key new\n"
            "api web → http://127.0.0.1:8080/ (local)\n"
            "api start | stop | restart | stats | status | test | models | ask \"Once\""),
    "engine": ("Moteur CPU llama.cpp", "llama.cpp CPU engine",
               "engine version | config | start | stop | status | bench | logs"),
    "monitor": ("Actualisation toutes les 2 s, Ctrl+C pour quitter", "Refresh every 2s, Ctrl+C to quit",
                "monitor | monitor once"),
    "sshctl": ("os → Administration et SSH : admin par clé uniquement, mot de passe pour sudo.",
                "os → Administration and SSH: key-only admin login, password for sudo.",
                "sshctl status | fingerprint | keys | import FILE.pub | paste | password | start | stop | restart"),
    "services": ("Services locaux", "Local services", "services list | status | start|stop|restart ai|ssh"),
    "logs": ("Journaux", "Logs", "logs boot | ai | kernel"),
    "usb": ("Support amovible en lecture seule", "Read-only removable media",
            "usb list | mount /dev/sdb1 | eject   (/run/usb)"),
    "disk": ("Stockage", "Storage", "disk list | usage | health"),
    "dev": ("os → Applications → Tester C/C++ : compiler, lier et exécuter deux exemples hors ligne.",
            "os → Applications → Test C/C++: compile, link and run two offline examples.",
            "dev status | test | new python|node|cpp NAME"),
    "install-os": ("Installation sur un disque vide ou à effacer", "Install to a blank or erasable disk",
                   "install-os list | install-os /dev/vdb"),
    "update": ("Mise à jour signée et démarrage unique", "Signed update and one-time trial",
               "update status | trust FILE.pub | apply DIR | confirm | rollback"),
    "app": ("Applications depuis les sources : Git, archive HTTPS ou dossier. Compilation isolée,\n"
            "puis installation dans /data/apps/NOM/VERSION et bascule atomique.\n"
            "Lancement : script run, index.js ou exécutable unique dans bin/.\n"
            "Service : script service, deux relances au plus, jusqu’au redémarrage.",
            "Applications from source: Git, HTTPS archive or folder. Isolated build,\n"
            "then install under /data/apps/NAME/VERSION with atomic switch.\n"
            "Run: run script, index.js or single executable under bin/.\n"
            "Service: service script, up to two retries, until reboot.",
            "app install SOURCE [NOM] | app list | app run NOM | app update NOM | app rollback NOM\n"
            "app remove NOM | app service NOM start|stop|status"),
    "keyboard": ("Disposition du clavier console (AZERTY par défaut)",
                 "Console keyboard layout (AZERTY by default)",
                 "keyboard [fr|us|de|es|it|be|ch|uk|pt|nl] | keyboard set fr | keyboard list"),
    "time": ("Horloge, RTC et NTP (chrony)", "Clock, RTC and NTP (chrony)",
             "time status | time sync"),
    "version": ("Version du système, du noyau et du moteur", "System, kernel and engine version",
                "version"),
    "hardware": ("Matériel : CPU, mémoire, disques, GPU, thermique, batterie, firmwares.",
                 "Hardware: CPU, memory, disks, GPU, thermal, battery, firmware.",
                 "hardware | hardware firmware [add NOM FICHIER]"),
}


def help_for(cmd):
    if cmd in ("cpu", "gpu", "ram", "thermal", "battery"):
        print(cmd, tr(": diagnostic matériel", ": hardware diagnostics"))
        return
    require(cmd in USAGE, "Commande inconnue : aide", "Unknown command: help")
    fr, en, usage = USAGE[cmd]
    print(tr(fr, en), usage, sep="\n")


def ssh(action, args):
    base = Path("/cfg/ssh")
    keys = base / "admin_authorized_keys"
    disabled = base / 'disabled'
    if action in ("", "status", "fingerprint"):
        run("ssh-keygen", "-lf", base / "ssh_host_ed25519_key.pub")
        if action != "fingerprint":
            print("sshd:", "ON" if subprocess.call(["pidof", "sshd"], stdout=subprocess.DEVNULL) == 0 else "OFF")
            print('SSH: admin | publickey | root: OFF | aios: OFF')
            if os.geteuid() == 0:
                from admin import HASH
                print('sudo:', shutil.which('sudo') or tr('absent', 'missing'),
                      '|', tr('mot de passe défini', 'password set') if HASH.exists() else tr('mot de passe à définir', 'set password first'))
        return
    if action == "keys":
        print(keys.read_text() if keys.exists() else "-")
        return
    root()
    mounted(Path("/cfg"))
    if action == 'password':
        from admin import change_password
        return change_password()
    if action in ('import', 'paste'):
        require(len(args) == (1 if action == 'import' else 0), 'Voir aide sshctl', 'See help sshctl')
        key = (Path(args[0]).read_text() if args else input(tr('Clé publique : ', 'Public key: '))).strip()
        require("\n" not in key and key.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-sha2-")),
                "Clé publique attendue.", "Expected public key.")
        run('ssh-keygen', '-lf', '-', input=(key + '\n').encode())
        old = keys.read_text().splitlines() if keys.exists() else []
        if key not in old:
            save(keys, "\n".join(old + [key]) + "\n", 0o644)
        if not disabled.exists():
            ssh('start', [])
        print(tr('Clé admin enregistrée', 'Admin key saved'))
        return
    require(action in ("start", "stop", "restart"), "Voir aide sshctl", "See help sshctl")
    pid = Path("/run/sshd.pid")
    if action == 'stop':
        save(disabled, '1\n')
    else:
        require(keys.is_file() and keys.stat().st_size, 'Importez une clé admin', 'Import an admin key')
        disabled.unlink(missing_ok=True)
    if action != "start" and pid.exists():
        number = int(pid.read_text())
        require(number > 1 and os.readlink(f"/proc/{number}/exe") == "/usr/sbin/sshd",
                "PID SSH invalide", "Invalid SSH PID")
        os.kill(number, 15)
        for _ in range(30):
            if not pid.exists():
                break
            time.sleep(.1)
        require(not pid.exists(), 'Arrêt SSH incomplet', 'SSH shutdown incomplete')
    if action != "stop" and not pid.exists():
        run("/usr/sbin/sshd", "-t")
        run("/etc/init.d/S50sshd", "start")
        for _ in range(30):
            if pid.is_file():
                return
            time.sleep(.1)
        raise ValueError(tr('Démarrage SSH impossible', 'SSH failed to start'))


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


def test_sdk():
    import pwd
    import tempfile
    account = pwd.getpwnam('nobody') if os.geteuid() == 0 else None
    with tempfile.TemporaryDirectory(dir='/tmp') as folder:
        opts = dict(cwd=folder, env=dict(HOME=folder, PATH='/usr/bin:/bin', TMPDIR=folder),
                    timeout=120, stdin=subprocess.DEVNULL)
        if account:
            os.chown(folder, account.pw_uid, account.pw_gid)
            opts.update(user=account.pw_uid, group=account.pw_gid, extra_groups=[])
        for driver, file, source, flags in (
            ('cc', 'test.c', '#include <stdio.h>\n#include <math.h>\n'
             'int main(int n,char **v){printf("%.0f\\n",sqrt(1763.0+n));}\n', ['-lm']),
            ('c++', 'test.cpp', '#include <iostream>\n#include <thread>\n'
             'int main(){int n=0; std::thread t([&]{n=42;}); t.join(); std::cout<<n<<"\\n";}\n',
             ['-std=c++17', '-pthread'])):
            # The test only compiles these built-in sources, never user files.
            path = Path(folder) / file
            with path.open('x') as out:
                out.write(source)
                os.fchmod(out.fileno(), 0o644)
            print(driver, tr('compilation…', 'compiling…'), flush=True)
            run(driver, file, *flags, '-o', file + '.out', **opts)
            result = run('./' + file + '.out', stdout=subprocess.PIPE, **opts)
            require(result.stdout.strip() == b'42', 'Résultat incorrect', 'Incorrect result')
            print(driver, 'OK (42)', flush=True)


def clock(action, args):
    """Show the clock/RTC/NTP state and allow a one-shot correction."""
    require(action in ('', 'status', 'show', 'sync'),
            'os time [status|sync]', 'os time [status|sync]')
    if action == 'sync':
        root()
        require(shutil.which('chronyc'), 'chrony absent', 'chrony missing')
        try:
            run('chronyc', 'makestep')
        except subprocess.CalledProcessError:
            raise ValueError(tr('Synchronisation impossible (chronyd arrêté ?)',
                                'Cannot sync (chronyd stopped?)'))
        if time.gmtime().tm_year < 2024:
            print(tr('[!] Horloge toujours incorrecte : aucune source NTP joignable.',
                     '[!] Clock still wrong: no reachable NTP source.'))
        else:
            print(time.strftime('%Y-%m-%d %H:%M:%S %Z (%z)'))
        return
    print(time.strftime('%Y-%m-%d %H:%M:%S %Z (%z)'))
    if time.gmtime().tm_year < 2024:
        print(tr('[!] Horloge probablement incorrecte', '[!] Clock probably wrong'))
    if shutil.which('chronyc'):
        proc = subprocess.run(['chronyc', 'tracking'], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout.splitlines()[:6]:
            print(' ', line)
    if os.geteuid() == 0 and shutil.which('hwclock'):
        try:
            print(tr('RTC :', 'RTC:'), output('hwclock', '-r').strip())
        except subprocess.CalledProcessError:
            print(tr('RTC : illisible', 'RTC: unreadable'))


def keyboard(action, args):
    """Console keymap: persisted in /cfg/aios/keymap, applied at boot."""
    keymaps = ('fr', 'us', 'de', 'es', 'it', 'be', 'ch', 'uk', 'pt', 'nl')
    path = CFG / 'keymap'
    if action in ('', 'status', 'show'):
        current = path.read_text().strip() if path.exists() else 'fr'
        print(tr('Disposition clavier :', 'Keyboard layout:'), current)
        return
    if action == 'list':
        print(' '.join(keymaps))
        return
    # `keyboard fr` is a shorthand for `keyboard set fr`.
    if action in keymaps and not args:
        action, args = 'set', [action]
    require(action == 'set' and len(args) == 1 and args[0] in keymaps,
            'keyboard ' + '|'.join(keymaps), 'keyboard ' + '|'.join(keymaps))
    root()
    mounted(CFG.parent)
    applied = True
    if shutil.which('loadkeys'):
        applied = subprocess.call(['loadkeys', args[0]], stderr=subprocess.DEVNULL) == 0
    save(path, args[0] + '\n', 0o644)
    print(tr('Enregistré :', 'Saved:'), args[0],
          '' if applied else tr('(application immédiate impossible, actif au prochain démarrage)',
                                '(not applied now, active at next boot)'))


def disk_health():
    """SMART overall-health per physical disk. Read-only; may spin up disks."""
    root()
    require(shutil.which('smartctl'), 'smartctl absent', 'smartctl missing')
    bad = 0
    for entry in sorted(Path('/sys/block').iterdir()):
        name = entry.name
        if name.startswith(('loop', 'ram', 'zram', 'sr')):
            continue
        dev = Path('/dev') / name
        if not dev.exists():
            continue
        proc = subprocess.run(['smartctl', '-H', str(dev)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
        text = proc.stdout or ''
        if 'FAILED' in text:
            status = 'FAILED'
            bad += 1
        elif 'PASSED' in text or 'OK' in text:
            status = 'OK'
        else:
            status = 'n/a'
        line = next((l.strip() for l in text.splitlines()
                     if 'overall-health' in l.lower() or 'SMART Health' in l
                     or 'self-assessment' in l.lower()), '')
        print(f"{name:8} {status:7} {line}")
    flag = DATA / 'aios' / 'disk-warning'
    if bad:
        flag.parent.mkdir(parents=True, exist_ok=True)
        save(flag, '1\n', 0o644)
        raise ValueError(tr(f"{bad} disque(s) en échec SMART",
                            f"{bad} disk(s) failed SMART"))
    flag.unlink(missing_ok=True)


def firmware(action, args):
    """Report firmware the kernel failed to load, and add a file from USB/disk.

    ``add NOM FICHIER`` keeps the kernel's relative path (e.g. amdgpu/xxx.bin);
    ``add FICHIER`` copies to the file's basename only."""
    import re as _re
    base = DATA / 'firmware'
    if action in ('', 'status', 'missing', 'list'):
        proc = subprocess.run(['dmesg'], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True)
        if proc.returncode != 0 or not (proc.stdout or '').strip():
            print(tr('[!] Journal noyau illisible (dmesg restreint).',
                     '[!] Kernel log unreadable (dmesg restricted).'))
        else:
            missing = sorted(set(_re.findall(r'Direct firmware load for (\S+) failed', proc.stdout))
                             | set(_re.findall(r'firmware: failed to load (\S+)', proc.stdout)))
            if missing:
                for name in missing:
                    print('  ' + tr('manquant :', 'missing:'), name)
            else:
                print(tr('Aucun firmware manquant détecté.', 'No missing firmware detected.'))
        if base.is_dir():
            print(tr('Dépôt de firmwares :', 'Firmware store:'), base)
        print(tr('Ajouter : os hardware firmware add NOM FICHIER',
                 'Add: os hardware firmware add NAME FILE'))
        return
    if action == 'add' and len(args) >= 1:
        root()
        if len(args) >= 2:
            name, src_path = args[0], args[1]
            require(all(c and c not in ('.', '..') and _re.fullmatch(r'[A-Za-z0-9_.+-]+', c)
                       for c in name.split('/')) and not name.startswith('/'),
                    'Nom de firmware invalide', 'Invalid firmware name')
        else:
            src_path = args[0]
            name = Path(src_path).name
        src = Path(src_path)
        require(src.is_file() and not src.is_symlink(), 'Fichier absent', 'File not found')
        base.mkdir(parents=True, exist_ok=True)
        dest = base / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        dest.chmod(0o644)
        print(tr('Firmware ajouté :', 'Firmware added:'), dest)
        print(tr('Rechargez le pilote ou redémarrez.', 'Reload the driver or reboot.'))
        return
    require(False, 'os hardware firmware [add NOM FICHIER]', 'os hardware firmware [add NAME FILE]')


def version(action, args):
    """Show version, kernel and engine version (os version)."""
    path = Path('/etc/aios/version')
    print(path.read_text().strip() if path.exists() else 'IAOs / Nodia Studio 1.1')
    u = os.uname()
    print('Linux', u.release, '|', u.machine)
    try:
        out = subprocess.run(['llama-server', '--version'], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=5)
        lines = (out.stdout or '').strip().splitlines()
        if lines:
            print('llama.cpp:', lines[0][:100])
    except (OSError, subprocess.TimeoutExpired):
        pass


def system(cmd, action, args):
    if cmd == "ram" and action == "swap":
        from disk_swap import configure
        return configure(args)
    if cmd == "keyboard":
        return keyboard(action, args)
    if cmd == "time":
        return clock(action, args)
    if cmd == "version":
        return version(action, args)
    if cmd == "hardware" and action == "firmware":
        sub, *rest = args or ['']
        return firmware(sub, rest)
    if cmd in ("hardware", "cpu", "gpu", "ram", "thermal", "battery"):
        report = output("aios-hwdetect", tr("--fr", "--en"))
        section = {"cpu": "CPU", "gpu": "GPU / VULKAN", "ram": "MEM",
                   "thermal": "THERMAL", "battery": "BATTERY"}.get(cmd)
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
        elif cmd == "disk" and action == "health":
            return disk_health()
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
        if action == 'test':
            return test_sdk()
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
