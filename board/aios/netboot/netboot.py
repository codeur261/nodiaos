"""Network installer running as PID 1 from the small USB initramfs."""
import http.client
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, "/usr/lib/nodia")
import common
from common import require, run, tr
from storage import FILES, MIB, install


class Remote:
    def __init__(self, address):
        self.address = str(ipaddress.IPv4Address(address))
        self.pinned = Path("/manifest.json").read_bytes()
        self.manifest = json.loads(self.pinned)
        self.sizes = self.manifest["sizes"]

    def request(self, method, name, size, dest=None):
        conn = http.client.HTTPConnection(self.address, 8090, timeout=20)
        try:
            conn.request(method, "/" + name)
            r = conn.getresponse()
            require(r.status == 200 and r.getheader("Content-Length") == str(size)
                    and not r.getheader("Transfer-Encoding"),
                    "Serveur ou version incompatible.", "Server or version mismatch.")
            if method == "HEAD":
                return
            if dest is None:
                require(r.read(size) == self.pinned, "Mauvaise version IAOs", "Wrong IAOs build")
                return
            count = 0
            while count < size:
                chunk = r.read(min(MIB, size - count))
                require(chunk, "Transfert interrompu", "Transfer interrupted")
                dest.write(chunk)
                count += len(chunk)
                print(f"\r{name}: {count * 100 // size}%", end="")
            print()
        finally:
            conn.close()

    def preflight(self):
        self.request("GET", "manifest.json", len(self.pinned))
        for name in FILES:
            self.request("HEAD", name, self.sizes[name])
        print("IAOs HTTP OK |", sum(self.sizes.values()), "B")

    def fetch(self, name, dest):
        self.request("GET", name, self.sizes[name], dest)


def network():
    devices = sorted(d.name for d in Path("/sys/class/net").iterdir()
                     if (d / "device").exists() and (d / "type").read_text().strip() == "1")
    require(devices, "Aucune interface Ethernet. Utilisez la clé Live.", "No Ethernet. Use the Live USB.")
    print("Ethernet:", ", ".join(devices))
    iface = devices[0] if len(devices) == 1 else input("Interface: ").strip()
    require(iface in devices, "Interface inconnue", "Unknown interface")
    run("ip", "link", "set", iface, "up")
    if subprocess.call(["udhcpc", "-i", iface, "-q", "-n", "-t", "4", "-s", "/dhcp"]):
        addr = ipaddress.IPv4Interface(input("IP/CIDR (192.168.1.50/24): ").strip())
        run("ip", "addr", "add", str(addr), "dev", iface)
        gw = input(tr("Passerelle (facultative) : ", "Gateway (optional): ")).strip()
        if gw:
            run("ip", "route", "replace", "default", "via", str(ipaddress.IPv4Address(gw)))
    run("ip", "addr", "show", iface)


connected = False
while True:
    try:
        address = input("\nIP serveur / Server IPv4  [fr, en, net, reboot, off] > ").strip()
        if address in ("fr", "en"):
            common.LANG = address
            continue
        if address in ("off", "reboot"):
            os.sync()
            run("poweroff" if address == "off" else "reboot", "-f")
            continue
        if address == "net":
            connected = False
            continue
        remote = Remote(address)
        if not connected:
            network()
            connected = True
        remote.preflight()
        install("list", remote)
        target = input(tr("Disque cible (Entrée = annuler) : ", "Target disk (Enter to cancel): ")).strip()
        if target:
            install(target, remote)
    except (Exception, KeyboardInterrupt) as error:
        print("IAOs:", error)
