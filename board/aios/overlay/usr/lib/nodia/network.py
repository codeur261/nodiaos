"""Ethernet, Wi-Fi profiles and hostname. Secrets stay on CFG only."""
import getpass
import hashlib
import ipaddress
import json
import os
import re
import select
import signal
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import warnings
from common import CFG, RUN, confirm, mounted, output, read_json, require, root, run, save, tr

NET = Path("/sys/class/net")
PROFILE = CFG / "network.json"
WIFI = CFG / "wifi.json"
WPA = CFG / "wifi.conf"
CERTS = CFG / "wifi-certs"
PID = RUN / "wifi.pid"
HOSTNAME = CFG / "hostname"
ZONES = Path('/usr/share/zoneinfo')
ZONE = CFG / 'timezone'
NAME_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def secret(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise ValueError(tr('Saisie masquée indisponible', 'Hidden input unavailable')) from None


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


def radios():
    return sorted(p.name for p in NET.iterdir() if (p / "wireless").exists() or (p / "phy80211").exists())


def radio():
    devices = radios()
    require(devices, "Aucune carte Wi-Fi détectée. Voir : hardware", "No wireless device. See: hardware")
    preferred = wifi_state().get('iface')
    return preferred if preferred in devices else devices[0]


def wired():
    devices = [p for p in NET.iterdir() if (p / "device").exists() and p.name not in radios()
               and (p / "type").read_text().strip() == '1']
    return sorted(p.name for p in devices)


def quote(value, label):
    require(isinstance(value, str) and value.isprintable() and len(value.encode()) <= 256,
            f"{label} invalide", f"Invalid {label}")
    if any(c in value for c in '"\\#'):
        return value.encode().hex()
    return '"' + value + '"'


def wifi_state():
    data = read_json(WIFI)
    networks = data.get("networks", [])
    require(isinstance(networks, list), "wifi.json invalide", "Invalid wifi.json")
    return data


def personal_psk(password, ssid):
    if hasattr(hashlib, 'pbkdf2_hmac'):
        return hashlib.pbkdf2_hmac('sha1', password, ssid, 4096, 32)
    # Minimal Python builds omit _hashlib. Use the same OpenSSL primitive.
    import ctypes
    derive = ctypes.CDLL('libcrypto.so.3').PKCS5_PBKDF2_HMAC_SHA1
    derive.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    result = ctypes.create_string_buffer(32)
    require(derive(password, len(password), ssid, len(ssid), 4096, 32, result) == 1,
            'Erreur OpenSSL', 'OpenSSL error')
    return result.raw


def wpa_block(net):
    kind = net["security"]
    lines = ["network={", f"\tssid={net['ssid'].encode().hex()}"]
    if net.get("hidden"):
        lines.append("\tscan_ssid=1")
    lines.append(f"\tpriority={int(net.get('priority', 0))}")
    if kind == "open":
        lines.append("\tkey_mgmt=NONE")
    elif kind == "personal":
        lines += ["\tkey_mgmt=WPA-PSK SAE", "\tieee80211w=1"]
        # Embedded quotes can cause a following '#' to start a comment.
        # Use a raw WPA2 PSK and the separate byte-string SAE password.
        password = net['password'].encode()
        psk = personal_psk(password, net['ssid'].encode())
        lines += ['\tpsk=' + psk.hex(), '\tsae_password=' + password.hex()]
    elif kind == "enterprise":
        eap = net["eap"]
        require(eap in ("PEAP", "TTLS", "TLS"), "EAP choisi : PEAP, TTLS ou TLS", "Choose EAP: PEAP, TTLS or TLS")
        lines += ["\tkey_mgmt=WPA-EAP", f"\teap={eap}", "\tidentity=" + quote(net["identity"], "identité")]
        if net.get("anonymous"):
            lines.append("\tanonymous_identity=" + quote(net["anonymous"], "identité anonyme"))
        require(net.get('ca') and net.get('domain'), 'Domaine et CA obligatoires', 'Domain and CA required')
        lines.append("\tdomain_suffix_match=" + quote(net["domain"], "domaine"))
        lines.append("\tca_cert=" + quote(net["ca"], "certificat CA"))
        if eap == "TLS":
            lines.append("\tclient_cert=" + quote(net["client"], "certificat client"))
            lines.append("\tprivate_key=" + quote(net["key"], "clé privée"))
            if net.get("key_password"):
                lines.append("\tprivate_key_passwd=" + quote(net["key_password"], "phrase de clé"))
        else:
            lines.append("\tpassword=" + quote(net["password"], "mot de passe"))
            phase2 = net.get("phase2") or ("auth=MSCHAPV2" if eap == "PEAP" else "auth=PAP")
            lines.append("\tphase2=" + quote(phase2, "phase2"))
    else:
        raise ValueError(tr("Type Wi-Fi inconnu", "Unknown Wi-Fi type"))
    lines.append("}")
    return "\n".join(lines)


def render_wpa(data):
    networks = sorted(data.get("networks", []), key=lambda n: -int(n.get("priority", 0)))
    text = "ctrl_interface=/run/wpa_supplicant\nupdate_config=0\n"
    if data.get("country"):
        text += "country=" + data["country"] + "\n"
    text += "\n".join(wpa_block(n) for n in networks) + ("\n" if networks else "")
    return text


def write_wpa():
    save(WPA, render_wpa(wifi_state()))


def cert(source, label):
    path = Path(source)
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 1024**2,
            f"{label} introuvable", f"{label} not found")
    CERTS.mkdir(mode=0o700, exist_ok=True)
    contents = path.read_bytes()
    dest = CERTS / (label + "-" + hashlib.sha256(contents).hexdigest())
    if not dest.exists():
        with dest.open('xb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
    return str(dest)


def save_wifi(net):
    mounted(CFG.parent)
    wpa_block(net)
    data = wifi_state()
    others = [n for n in data.get("networks", []) if n["ssid"] != net["ssid"]]
    data["networks"] = sorted(others + [net], key=lambda n: -int(n.get("priority", 0)))
    save(WIFI, json.dumps(data, sort_keys=True))
    write_wpa()


def wifi_process(iface):
    if not PID.is_file():
        return False
    try:
        pid = int(PID.read_text())
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        return (os.readlink(f"/proc/{pid}/exe") == "/usr/sbin/wpa_supplicant"
                and os.fsencode(iface) in cmdline and os.fsencode(str(WPA)) in cmdline)
    except (OSError, ValueError):
        return False


def control(iface, *args):
    reply = subprocess.check_output(["wpa_cli", "-i", iface, *args], text=True, timeout=5)
    require(reply.strip() == "OK",
            "Commande Wi-Fi refusée", "Wi-Fi command rejected")


def start_wifi(iface, *, dhcp=True, selected=None):
    from sharing import check_firewall
    check_firewall()
    require(WPA.is_file(), "Aucun réseau Wi-Fi enregistré", "No saved Wi-Fi network")
    run("ip", "link", "set", "dev", iface, "up")
    data = wifi_state()
    if data.get("country"):
        run("iw", "reg", "set", data["country"])
    if not wifi_process(iface):
        if PID.exists():
            PID.unlink()
        run("wpa_supplicant", "-B", "-P", PID, "-i", iface, "-c", WPA)
    else:
        control(iface, "reconfigure")
        control(iface, "reconnect")
    try:
        if selected is not None:
            control(iface, "select_network", str(selected))
        _wait_wifi(iface, selected)
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        if selected is not None:
            try:
                control(iface, 'enable_network', 'all')
            except (OSError, ValueError, subprocess.SubprocessError) as cleanup:
                raise error from cleanup
        raise
    if selected is not None:
        control(iface, 'enable_network', 'all')
    if dhcp:
        stop_dhcp(iface)
        run(*dhcp_args(iface))


def _wait_wifi(iface, selected):
    deadline = time.monotonic() + 20
    for _ in range(40):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        state = subprocess.run(["wpa_cli", "-i", iface, "status"], capture_output=True,
                               text=True, timeout=min(5, remaining))
        fields = dict(line.split('=', 1) for line in state.stdout.splitlines() if '=' in line)
        if state.returncode == 0 and fields.get('wpa_state') == 'COMPLETED' and (
                selected is None or fields.get('id') == str(selected)):
            return
        time.sleep(.5)
    raise ValueError(tr("Wi-Fi non connecté : vérifiez le mot de passe et le signal",
                        "Wi-Fi not connected: check password and signal"))


def validate(profile):
    iface = profile["iface"]
    require(iface in os.listdir(NET) and iface != "lo", "Interface inconnue", "Unknown interface")
    require(profile['mode'] in ('static', 'dhcp'), 'Mode inconnu', 'Unknown mode')
    if profile["mode"] == "static":
        address = ipaddress.IPv4Interface(profile["address"])
        gateway = ipaddress.IPv4Address(profile["gateway"])
        require(gateway in address.network and gateway != address.ip and
                not {gateway, address.ip}.intersection((address.network.network_address, address.network.broadcast_address)),
                "Adresse ou passerelle invalide", "Invalid address or gateway")
        addr, gw = str(address), str(gateway)
        servers = profile['dns']
        dns = [str(ipaddress.IPv4Address(server)) for server in ([servers] if isinstance(servers, str) else servers)]
        require(dns, 'DNS requis', 'DNS required')
        return addr, gw, dns


def apply(profile, *, selected=None):
    static = validate(profile)
    iface = profile['iface']
    stop_dhcp(iface)
    run("ip", "link", "set", "dev", iface, "up")
    if profile.get("wireless"):
        start_wifi(iface, dhcp=profile["mode"] == "dhcp", selected=selected)
    if profile["mode"] == "static":
        addr, gw, dns = static
        run("ip", "-4", "addr", "flush", "dev", iface, "scope", "global")
        run("ip", "addr", "add", addr, "dev", iface)
        run("ip", "route", "replace", "default", "via", gw, "dev", iface)
        save(Path("/run/resolv.conf"), "".join("nameserver " + server + "\n" for server in dns), 0o644)
    elif not profile.get("wireless"):
        run("ip", "-4", "addr", "flush", "dev", iface, "scope", "global")
        save(Path("/run/resolv.conf"), "", 0o644)
        run(*dhcp_args(iface))


def legacy_profile(iface):
    path = CFG / 'network.conf'
    fields = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            key, sep, value = line.partition('=')
            if sep:
                fields[key] = value.strip('"')
    require(not fields.get('WIFI_SSID'),
            'Ancien profil Wi-Fi actif : migration requise avant modification',
            'Legacy Wi-Fi profile active: migrate before making changes')
    fallback = fields.get('IFACE') or next(iter(wired()), iface)
    if fields.get('MODE') == 'static':
        # A legacy profile may omit DNS or a gateway. In that case leave the
        # working link untouched rather than guess how to restore it.
        old = dict(mode='static', iface=fallback, address=fields.get('ADDRESS', ''),
                   gateway=fields.get('GATEWAY', ''), dns=fields.get('DNS', '').split())
        validate(old)
        return old
    return dict(mode='dhcp', iface=fallback)


def change(profile, *, selected=None):
    from sharing import check_firewall
    check_firewall()
    validate(profile)
    previous = PROFILE.read_text() if PROFILE.exists() else None
    fallback = Path('/run/aios-network-fallback')
    if fallback.exists():
        old = dict(mode='dhcp', iface=next(iter(wired()), profile['iface']))
    else:
        old = json.loads(previous) if previous else legacy_profile(profile['iface'])
    try:
        if (old.get('wireless') and profile.get('wireless') and old['iface'] != profile['iface']
                and wifi_process(old['iface'])):
            stop_dhcp(old['iface'])
            control(old['iface'], 'terminate')
        apply(profile, selected=selected)
        save(PROFILE, json.dumps(profile))
        fallback.unlink(missing_ok=True)
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt):
        try:
            if profile['iface'] != old['iface']:
                stop_dhcp(profile['iface'])
                if profile.get('wireless') and wifi_process(profile['iface']):
                    control(profile['iface'], 'terminate')
                run('ip', '-4', 'addr', 'flush', 'dev', profile['iface'], 'scope', 'global')
            apply(old)
        finally:
            if previous is None:
                PROFILE.unlink(missing_ok=True)
            elif not PROFILE.exists() or previous != PROFILE.read_text():
                save(PROFILE, previous)
        print(tr('Réseau précédent restauré', 'Previous network restored'))
        raise


def select_saved(ssid):
    iface = radio()
    networks = sorted(wifi_state().get('networks', []), key=lambda n: -int(n.get('priority', 0)))
    for index, net in enumerate(networks):
        if net['ssid'] == ssid:
            change(dict(mode="dhcp", iface=iface, wireless=True), selected=index)
            return
    raise ValueError(tr("Réseau Wi-Fi inconnu", "Unknown Wi-Fi network"))


def hostname(action, args):
    if action == "":
        print(output("hostname"))
        return
    root()
    mounted(CFG.parent)
    require(len(args) == 1 and NAME_RE.fullmatch(args[0]),
            "Nom : 1–63 lettres minuscules, chiffres ou tirets", "Name: 1-63 lowercase letters, digits or dashes")
    run("hostname", args[0])
    save(HOSTNAME, args[0] + "\n", 0o644)
    print(tr("Nom d’hôte enregistré :", "Hostname saved:"), args[0])


def add_wifi(action, args):
    require(len(args) in (1, 2) and args[1:] in ([], ['hidden']), "Voir aide wifi", "See help wifi")
    ssid, hidden = args[0], len(args) == 2
    require(ssid.isprintable() and 1 <= len(ssid.encode()) <= 32, "SSID invalide", "Invalid SSID")
    if action == "open":
        net = dict(ssid=ssid, security="open", priority=0, hidden=hidden)
    elif action == "personal":
        password = secret(tr("Mot de passe WPA2/WPA3 : ", "WPA2/WPA3 password: "))
        require(8 <= len(password) <= 63 and password.isascii() and password.isprintable(),
                "Mot de passe incompatible", "Unsupported passphrase")
        net = dict(ssid=ssid, security="personal", password=password, priority=0, hidden=hidden)
    else:
        eap = input("EAP [PEAP/TTLS/TLS] : ").strip().upper()
        require(eap in ('PEAP', 'TTLS', 'TLS'), 'EAP invalide', 'Invalid EAP')
        identity = input(tr("Identité : ", "Identity: ")).strip()
        require(identity and " " not in identity, "Identité invalide", "Invalid identity")
        net = dict(ssid=ssid, security="enterprise", eap=eap, identity=identity, priority=0, hidden=hidden)
        net["anonymous"] = input(tr("Identité anonyme (facultatif) : ", "Anonymous identity (optional): ")).strip()
        domain = input(tr("Domaine du certificat serveur : ", "Server certificate domain: ")).strip().lower()
        require(len(domain) <= 253 and '.' in domain and all(NAME_RE.fullmatch(s) for s in domain.split('.')),
                'Domaine invalide', 'Invalid domain')
        net["domain"] = domain
        ca = input(tr("Certificat CA (obligatoire) : ", "CA certificate (required): ")).strip()
        net["ca"] = cert(ca, "CA")
        if eap == "TLS":
            net["client"] = cert(input(tr("Certificat client : ", "Client certificate: ")).strip(), "client")
            net["key"] = cert(input(tr("Clé privée : ", "Private key: ")).strip(), "private-key")
            net["key_password"] = secret(tr("Phrase de la clé (facultatif) : ", "Key passphrase (optional): "))
        else:
            password = secret(tr("Mot de passe : ", "Password: "))
            require(password and password.isprintable(), "Mot de passe invalide", "Invalid password")
            net["password"] = password
            if eap == "TTLS":
                net["phase2"] = input("phase2 [auth=PAP] : ").strip() or "auth=PAP"
                require(net["phase2"] in ('auth=PAP', 'auth=MSCHAPV2', 'auth=CHAP', 'autheap=MSCHAPV2'),
                        'Phase 2 invalide', 'Invalid phase 2')
    save_wifi(net)
    print(tr("Réseau enregistré :", "Network saved:"), ssid)
    if radios():
        select_saved(ssid)
    else:
        print(tr("Aucune carte Wi-Fi : profil enregistré hors ligne.", "No Wi-Fi adapter: saved offline."))


def wifi_status():
    if not radios():
        print(tr("Aucune carte Wi-Fi", "No Wi-Fi adapter"))
        return
    iface = radio()
    print(tr("Interface :", "Interface:"), iface)
    run("wpa_cli", "-i", iface, "status")
    data = wifi_state()
    for net in sorted(data.get("networks", []), key=lambda n: -int(n.get("priority", 0))):
        print(f"{net['priority']:3} {net['security']:10} {net['ssid']}"
              + (" (caché)" if net.get("hidden") else ""))


def portal():
    url = "http://connectivitycheck.gstatic.com/generate_204"
    probe = subprocess.run(["curl", "-q", "--noproxy", "*", "-sS", "-o", "/dev/null",
                            "-w", "%{http_code}", "--max-time", "10", url],
                           capture_output=True, text=True)
    code = probe.stdout
    errors = {6: ("Échec DNS", "DNS lookup failed"),
              7: ("Connexion impossible", "Connection failed"),
              28: ("Délai dépassé", "Timeout")}
    fr, en = errors.get(probe.returncode, (f"curl {probe.returncode}",) * 2)
    require(probe.returncode == 0, "Sonde du portail : " + fr, "Portal probe: " + en)
    if code == "204":
        print(tr("Accès Internet direct : aucun portail.", "Direct Internet access: no portal."))
        return
    require(code in ('200', '301', '302', '303', '307', '308', '511'),
            'Réponse réseau indéterminée : ' + code, 'Unclear network response: ' + code)
    print(tr("Portail captif possible :", "Possible captive portal:"), url)
    require(shutil.which("links"), "Navigateur Links absent", "Links browser missing")
    confirm(tr("Ouvrir dans Links ?", "Open in Links?"))
    # A captive network controls the redirect and the page. Never give the
    # browser the privileges of the physical console or persist its history.
    opts = {}
    if os.geteuid() == 0:
        import pwd
        account = pwd.getpwnam('nobody')
        opts.update(user=account.pw_uid, group=account.pw_gid, extra_groups=[])
    with tempfile.TemporaryDirectory(prefix='portal-', dir='/tmp') as home:
        if opts:
            os.chown(home, opts['user'], opts['group'])
        env = dict(PATH='/usr/bin:/bin', TERM=os.getenv('TERM', 'vt100'), HOME=home)
        run('/usr/bin/links', '-anonymous', url, cwd='/', env=env, **opts)


def timezone(action, args):
    if action == 'zones':
        for region in sorted(ZONES.iterdir()):
            if region.name in ('right', 'posix') or not region.is_dir():
                continue
            for path in sorted(region.rglob('*')):
                if path.is_file():
                    print(path.relative_to(ZONES))
        return
    if action == 'timezone' and not args:
        print(Path('/run/timezone').read_text().strip() if Path('/run/timezone').is_file() else 'Etc/UTC')
        return
    root()
    if action == 'boot-zone':
        name = ZONE.read_text().strip() if ZONE.exists() else 'Etc/UTC'
    else:
        mounted(CFG.parent)
        require(len(args) == 1, 'Choisir un fuseau', 'Choose a time zone')
        name = args[0]
    target = (ZONES / name).resolve()
    require(re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){1,2}', name)
            and target.is_relative_to(ZONES) and target.is_file(),
            'Fuseau horaire inconnu', 'Unknown time zone')
    with target.open('rb') as stream:
        require(stream.read(4) == b'TZif', 'Fuseau invalide', 'Invalid time zone')
    if action != 'boot-zone':
        save(ZONE, name + '\n', 0o644)
    staged = Path('/run/localtime.next')
    staged.unlink(missing_ok=True)
    staged.symlink_to(target)
    staged.replace('/run/localtime')
    save(Path('/run/timezone'), name + '\n', 0o644)
    run('date')


def network(cmd, action, args):
    if cmd == "net":
        if action in ('timezone', 'zones', 'boot-zone'):
            return timezone(action, args)
        if action == 'firewall':
            root()
            return run('/usr/sbin/nft', 'list', 'table', 'inet', 'iaos')
        if action in ("", "status", "interfaces", "ip"):
            run("ip", "-br", "addr")
            run("ip", "route")
            print(tr("DNS :", "DNS:"), Path("/run/resolv.conf").read_text().strip() if Path("/run/resolv.conf").is_file() else "-")
            return
        if action in ("dns", "usage"):
            print(Path("/etc/resolv.conf" if action == "dns" else "/proc/net/dev").read_text())
            return
        if action == "route":
            return run("ip", "route")
        if action == "test":
            return run("curl", "-fsSI", "--max-time", "10", "https://huggingface.co/")
        if action == "portal":
            return portal()
        if action == "hostname":
            return hostname("" if not args else "set", args)
        root()
        if action in ('boot', 'check-firewall'):
            from sharing import check_firewall
            check_firewall()
            if action == 'check-firewall':
                return
            if PROFILE.is_file():
                return apply(read_json(PROFILE))
            if WIFI.is_file():
                try:
                    return start_wifi(radio())
                except (OSError, ValueError):
                    pass
            if wired():
                return apply(dict(mode="dhcp", iface=wired()[0]))
            return
        require((action == "dhcp" and len(args) == 1) or (action == "static" and len(args) >= 4),
                "Voir aide net", "See help net")
        profile = dict(mode=action, iface=args[0])
        if action == "static":
            profile.update(address=args[1], gateway=args[2], dns=args[3:])
        if args[0] in radios():
            profile["wireless"] = True
        mounted(CFG.parent)
        change(profile)
        print(tr("Configuration enregistrée. Vérifier : net status", "Saved. Check: net status"))
        return

    if action == "portal":
        return portal()
    if action == 'adapters':
        print(*radios(), sep='\n')
        return
    root()
    if action == "list":
        for net in sorted(wifi_state().get("networks", []), key=lambda n: -int(n.get("priority", 0))):
            print(f"{net['priority']:3} {net['security']:10} {net['ssid']}")
        return
    if action in ("", "status"):
        return wifi_status()
    if action == "scan":
        from sharing import check_firewall
        check_firewall()
        iface = radio()
        run("ip", "link", "set", iface, "up")
        for line in output("iw", "dev", iface, "scan").splitlines():
            if line.strip().startswith(("SSID:", "signal:", "Authentication suites:", "WPA:", "RSN:")):
                print(ascii(line.strip()))
        return
    mounted(CFG.parent)
    if action == 'adapter':
        require(len(args) == 1 and args[0] in radios(), 'Carte inconnue', 'Unknown adapter')
        if not PROFILE.exists():
            legacy_profile(args[0])
        data = wifi_state()
        previous = WIFI.read_text() if WIFI.exists() else None
        data['iface'] = args[0]
        try:
            save(WIFI, json.dumps(data))
            if data.get('networks'):
                change(dict(mode='dhcp', iface=args[0], wireless=True))
        except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt):
            if previous is None:
                WIFI.unlink(missing_ok=True)
            else:
                save(WIFI, previous)
            raise
        return
    if action in ("disconnect", "forget"):
        if action == "forget":
            require(len(args) == 1, "Voir aide wifi", "See help wifi")
            data = wifi_state()
            keep = [n for n in data.get("networks", []) if n["ssid"] != args[0]]
            require(len(keep) != len(data.get("networks", [])), "Réseau inconnu", "Unknown network")
            data["networks"] = keep
            save(WIFI, json.dumps(data, sort_keys=True))
            write_wpa()
            if keep:
                if radios() and wifi_process(radio()):
                    control(radio(), "reconfigure")
                return
            if read_json(PROFILE).get('wireless'):
                PROFILE.unlink(missing_ok=True)
        if radios():
            iface = radio()
            if wifi_process(iface):
                subprocess.call(["wpa_cli", "-i", iface, "disconnect"], stdout=subprocess.DEVNULL)
            stop_dhcp(iface)
            run("ip", "link", "set", iface, "down")
        return
    if action == "connect":
        require(len(args) == 1, "Voir aide wifi", "See help wifi")
        return select_saved(args[0])
    if action == "priority":
        require(len(args) == 2, "Voir aide wifi", "See help wifi")
        data = wifi_state()
        net = next((n for n in data.get("networks", []) if n["ssid"] == args[0]), None)
        require(net, "Réseau inconnu", "Unknown network")
        value = int(args[1])
        require(0 <= value <= 100, "Priorité : 0–100", "Priority: 0-100")
        net["priority"] = value
        save(WIFI, json.dumps(data, sort_keys=True))
        write_wpa()
        if radios() and wifi_process(radio()):
            control(radio(), "reconfigure")
        return
    if action == "country":
        require(len(args) == 1, "Voir aide wifi", "See help wifi")
        code = args[0].upper()
        require(re.fullmatch(r"[A-Z]{2}", code), "Code pays à deux lettres", "Two-letter country code")
        data = wifi_state()
        data["country"] = code
        save(WIFI, json.dumps(data, sort_keys=True))
        write_wpa()
        return
    require(action in ("open", "personal", "enterprise"), "Voir aide wifi", "See help wifi")
    return add_wifi(action, args)
