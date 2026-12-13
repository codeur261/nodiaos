"""Local and LAN API settings. Never pass credentials in argv."""
import hashlib
import ipaddress
import os
import re
import secrets
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from common import CFG, RUN, confirm, mounted, require, root, run, save, tr

KEYS = CFG / 'api.key'
MODE = CFG / 'api.lan'
CERT = CFG / 'api.crt'
PRIVATE = CFG / 'api.pem'
ACTIVE = RUN / 'lan.key'
TLS = RUN / 'api.crt'
RUNTIME_KEY = RUN / 'api.pem'
RULES = Path('/etc/nftables.conf')


def check_firewall():
    require(RULES.is_file(), 'Pare-feu absent', 'Missing firewall')
    chain = run('/usr/sbin/nft', 'list', 'chain', 'inet', 'iaos', 'input',
                stdout=subprocess.PIPE, text=True).stdout
    # Compare the immutable input chain, excluding the separate mutable port set.
    def rules(text):
        return [' '.join(line.split()) for line in text.split('chain input {', 1)[-1].split('}', 1)[0].splitlines()
                if line.strip()]
    require('chain input {' in chain and rules(chain) == rules(RULES.read_text())
            and re.search(r'type filter hook input priority [^;]+;\s*policy drop;', chain),
            'Politique de filtrage incorrecte', 'Invalid firewall policy')


def firewall(port=None):
    rules = 'flush set inet iaos api_ports\n'
    if port is not None:
        check_firewall()
        require(1024 <= int(port) <= 65535, 'Port invalide', 'Invalid port')
        rules += f'add element inet iaos api_ports {{ {int(port)} }}\n'
    run('/usr/sbin/nft', '-f', '-', input=rules.encode())


def keys():
    result = KEYS.read_text().splitlines() if KEYS.exists() else []
    require(all(re.fullmatch('[0-9a-f]{64}', k) for k in result),
            'Clés API invalides', 'Invalid API keys')
    return result


def identifier(key):
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def generate(address):
    ip = ipaddress.IPv4Address(address)
    require(not ip.is_unspecified and not ip.is_multicast, 'IPv4 invalide', 'Invalid IPv4')
    # A wrong clock yields a certificate with bad dates and broken TLS. Refuse
    # explicitly instead of disabling verification.
    require(time.gmtime().tm_year >= 2024,
            'Horloge incorrecte : corrigez la date (os time sync) avant HTTPS',
            'Clock is wrong: fix the date (os time sync) before HTTPS')
    name = socket.gethostname()
    require(re.fullmatch('[a-zA-Z0-9.-]+', name), 'Nom invalide', 'Invalid hostname')
    with tempfile.TemporaryDirectory(dir=RUN) as tmp:
        key, cert = Path(tmp) / 'key', Path(tmp) / 'cert'
        run('/usr/bin/openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256',
            '-noenc', '-days', '365', '-subj', '/CN=' + name,
            '-addext', f'subjectAltName=DNS:{name},DNS:localhost,IP:127.0.0.1,IP:{ip}',
            '-keyout', key, '-out', cert, stdin=subprocess.DEVNULL)
        save(PRIVATE, key.read_text())
        save(CERT, cert.read_text(), 0o644)


def clear():
    for path in (ACTIVE, TLS, RUNTIME_KEY):
        path.unlink(missing_ok=True)


def options(account):
    clear()
    if not MODE.exists():
        return '127.0.0.1', []
    mode = MODE.read_text().strip()
    require(mode in ('1', 'http', 'https'), 'Mode LAN invalide', 'Invalid LAN mode')
    tokens = keys()
    require(tokens, 'Clé API absente : api local', 'Missing API key: api local')
    save(ACTIVE, '\n'.join(tokens) + '\n')
    os.chown(ACTIVE, 0, account.pw_gid)
    ACTIVE.chmod(0o640)
    extra = ['--api-key-file', str(ACTIVE)]
    if mode == 'https':
        save(TLS, CERT.read_text(), 0o644)
        save(RUNTIME_KEY, PRIVATE.read_text())
        os.chown(RUNTIME_KEY, 0, account.pw_gid)
        RUNTIME_KEY.chmod(0o640)
        extra += ['--ssl-cert-file', str(TLS), '--ssl-key-file', str(RUNTIME_KEY)]
    return '0.0.0.0', extra


def endpoint(port):
    if TLS.is_file():
        return f'https://127.0.0.1:{port}', ['--cacert', str(TLS)]
    return f'http://127.0.0.1:{port}', []


def header():
    return ('Authorization: Bearer ' + ACTIVE.read_text().splitlines()[0] + '\n').encode()


def configure(action, args):
    from engine import launch, members
    from common import CURRENT
    root()
    mounted(CFG.parent)
    if action == 'certificate':
        return run('openssl', 'x509', '-in', CERT, '-noout', '-fingerprint', '-sha256', '-dates')
    if action == 'local':
        # A request to close LAN must never restore the public listener.
        launch('stop', [])
        MODE.unlink(missing_ok=True)
        if CURRENT.is_file():
            launch('start', [])
        print('localhost')
        return
    tokens = keys()
    if action == 'keys':
        for token in tokens:
            print(identifier(token))
        return
    if action == 'key' and (not args or args[0] not in ('new', 'add', 'remove')):
        selected = [k for k in tokens if not args or args == [identifier(k)]]
        require(selected, 'Clé absente', 'Missing key')
        print(selected[0])
        return
    before = {p: p.read_text() if p.exists() else None for p in (MODE, KEYS, PRIVATE, CERT)}
    running = bool(members())
    if action == 'key':
        if args == ['new']:
            confirm(tr('Remplacer toutes les clés API ?', 'Replace all API keys?'))
            tokens = [secrets.token_hex(32)]
        elif args == ['add']:
            require(len(tokens) < 32, 'Maximum 32 clés', 'Maximum 32 keys')
            tokens.append(secrets.token_hex(32))
        else:
            require(len(args) == 2 and args[0] == 'remove', 'Voir aide api', 'See help api')
            keep = [k for k in tokens if identifier(k) != args[1]]
            require(keep and len(keep) < len(tokens), 'Clé inconnue ou dernière clé', 'Unknown or last key')
            tokens = keep
    else:
        require((action == 'lan' and not args) or (action == 'https' and len(args) == 1),
                'Voir aide api', 'See help api')
        confirm(tr('Activer le partage IPv4 sur toutes les interfaces ?', 'Enable IPv4 sharing on all interfaces?'))
        if not tokens:
            tokens.append(secrets.token_hex(32))
    try:
        if action == 'https':
            generate(args[0])
        save(KEYS, '\n'.join(tokens) + '\n')
        if action != 'key':
            save(MODE, 'https\n' if action == 'https' else 'http\n')
        if MODE.exists() and (running or CURRENT.is_file()):
            launch('restart', [])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt):
        for path, content in before.items():
            if content is None:
                path.unlink(missing_ok=True)
            elif not path.exists() or path.read_text() != content:
                save(path, content, 0o644 if path == CERT else 0o600)
        if running and not members():
            launch('start', [])
        raise
    print(tr('Clés API (identifiants) :', 'API key IDs:'), *(identifier(k) for k in tokens))
