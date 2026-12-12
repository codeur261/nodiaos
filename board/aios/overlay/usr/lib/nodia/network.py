import getpass
import ipaddress
import json
import os
import select
import signal
from pathlib import Path
import subprocess
from common import CFG, RUN, mounted, output, read_json, require, root, run, save, tr

NET = Path("/sys/class/net")
PROFILE = CFG / "network.json"
WPA = CFG / "wifi.conf"
PID = RUN / "wifi.pid"


def dhcp_args(iface):
    return ["udhcpc", "-b", "-i", iface, "-s", "/usr/share/udhcpc/default.script"]


def stop_dhcp(iface):
    # This BusyBox build has no pidfile support. Match only our own command.
    expected = b"\0".join(os.fsencode(a) for a in dhcp_args(iface)) + b"\0"
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            with os.fdopen(os.pidfd_open(int(proc.name)), "rb") as handle:
                if (proc / "cmdline").read_bytes() != expected:
                    continue
                signal.pidfd_send_signal(handle.fileno(), signal.SIGTERM)
                poll = select.poll()
                poll.register(handle, select.POLLIN)
                require(poll.poll(3000), "Arrêt DHCP impossible", "Cannot stop DHCP")
        except (FileNotFoundError, ProcessLookupError):
            continue


def radio():
    devices = sorted(p.name for p in NET.iterdir() if (p / "wireless").exists()
                     or (p / "phy80211").exists())
    require(devices, "Aucune carte Wi-Fi détectée. Voir : hardware", "No wireless device. See: hardware")
    return devices[0]


def apply(profile):
    iface = profile["iface"]
    require(iface in os.listdir(NET) and iface != "lo", "Interface inconnue", "Unknown interface")
    if profile["mode"] == "static":
        addr = str(ipaddress.IPv4Interface(profile["address"]))
        gw = str(ipaddress.IPv4Address(profile["gateway"]))
        dns = str(ipaddress.IPv4Address(profile["dns"]))
    stop_dhcp(iface)
    run("ip", "link", "set", "dev", iface, "up")
    if profile.get("wireless") and not PID.exists():
        run("wpa_supplicant", "-B", "-P", PID, "-i", iface, "-c", WPA)
    if profile["mode"] == "static":
        run("ip", "-4", "addr", "flush", "dev", iface, "scope", "global")
        run("ip", "addr", "add", addr, "dev", iface)
        run("ip", "route", "replace", "default", "via", gw, "dev", iface)
        save(Path("/run/resolv.conf"), "nameserver " + dns + "\n", 0o644)
    else:
        run(*dhcp_args(iface))


def network(cmd, action, args):
    if cmd == "net":
        if action in ("", "status", "interfaces", "ip"):
            run("ip", "-br", "addr")
            return
        if action in ("dns", "usage"):
            print(Path("/etc/resolv.conf" if action == "dns" else "/proc/net/dev").read_text())
            return
        if action == "route":
            return run("ip", "route")
        if action == "test":
            return run("curl", "-fsSI", "--max-time", "10", "https://huggingface.co/")
        root()
        if action == "boot":
            return apply(read_json(PROFILE))
        require((action == "dhcp" and len(args) == 1) or (action == "static" and len(args) == 4),
                "Voir aide net", "See help net")
        profile = dict(mode=action, iface=args[0])
        if action == "static":
            profile.update(address=args[1], gateway=args[2], dns=args[3])
        if any((NET / args[0] / n).exists() for n in ("wireless", "phy80211")):
            profile["wireless"] = True
    else:
        if action == "list":
            return run("iw", "dev")
        iface = radio()
        if action in ("", "status"):
            return run("iw", "dev", iface, "link")
        root()
        if action == "scan":
            run("ip", "link", "set", iface, "up")
            for line in output("iw", "dev", iface, "scan").splitlines():
                if line.strip().startswith(("SSID:", "signal:")):
                    print(ascii(line.strip()))
            return
        mounted(CFG.parent)
        if action in ("disconnect", "forget"):
            stop_dhcp(iface)
            if PID.exists():
                run("wpa_cli", "-i", iface, "terminate")
            run("ip", "link", "set", iface, "down")
            if action == "forget":
                WPA.unlink(missing_ok=True)
                if read_json(PROFILE).get("wireless"):
                    PROFILE.unlink()
            return
        require(action == "connect" and len(args) == 1 and 1 <= len(args[0].encode()) <= 32,
                "Voir aide wifi", "See help wifi")
        require(not PID.exists(), "Exécutez wifi disconnect", "Run wifi disconnect")
        ssid = args[0].encode().hex()
        password = getpass.getpass(tr("Mot de passe WPA2 : ", "WPA2 password: "))
        require(8 <= len(password) <= 63 and password.isascii() and password.isprintable()
                and '"' not in password and "\\" not in password, "Mot de passe incompatible", "Unsupported passphrase")
        save(WPA, f'ctrl_interface=/run/wpa_supplicant\nnetwork={{\n ssid={ssid}\n psk="{password}"\n}}\n')
        profile = dict(mode="dhcp", iface=iface, wireless=True)
    mounted(CFG.parent)
    apply(profile)
    save(PROFILE, json.dumps(profile))
    print(tr("Configuration enregistrée. Vérifier : net status", "Saved. Check: net status"))
