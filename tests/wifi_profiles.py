"""Exercise the target's real configuration parser, without a radio."""
import secrets
import subprocess
import sys

sys.path.insert(0, '/usr/lib/nodia')
import network as net

assert not net.radios()
secret = 'T"\\#' + secrets.token_hex(12)
net.save_wifi(dict(ssid='Home', security='personal', password=secret, priority=1))
for method in ('PEAP', 'TTLS', 'TLS'):
    net.save_wifi(dict(ssid=method, security='enterprise', priority=2, identity='user"\\@example.org',
                       domain='example.org', eap=method, password=secret, ca='/run/test-ca.pem',
                       client='/run/test-user.pem', key='/run/test-key.pem'))
for file in (net.WPA, net.WIFI):
    assert file.stat().st_mode & 0o777 == 0o600
config = net.WPA.read_text()
assert config.count('network={') == 5 and 'country=FR' in config
assert 'scan_ssid=1' in config.split('network={')[1] and 'priority=23' in config.split('network={')[1]
assert config.count('domain_suffix_match=') == 3


def parse():
    # Capture the synthetic key material only in memory. Never print the dump.
    result = subprocess.run(['wpa_supplicant', '-dd', '-K', '-Dnl80211', '-iqa-absent', '-c', net.WPA],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
    assert result.returncode != 0  # the guest has no wireless device
    return result.stdout


try:
    good = parse()
    assert b'Failed to read or parse' not in good
    assert b'Failed to initialize driver' in good
    assert net.personal_psk(b'password', b'IEEE').hex() == (
        'f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e')
    derived = net.personal_psk(secret.encode(), b'Home')
    assert derived.hex(' ').encode() in good
    assert b'user"\\@example'.hex(' ').encode() in good
    assert good.count(secret.encode()[:12].hex(' ').encode()) >= 3
    net.save(net.WPA, config + 'unknown_qa_option=1\n')
    assert b'Failed to read or parse' in parse()
finally:
    net.write_wpa()
print('WPA_CONFIG_OK: open/hidden, WPA2+SAE, PEAP, TTLS, TLS; invalid option rejected; no association')

original = net.PROFILE.read_bytes()
prior = net.read_json(net.PROFILE)
run, save = net.run, net.save
for fault in ('route', 'save', 'legacy'):
    legacy = net.CFG / 'network.conf'
    if fault == 'legacy':
        net.save(legacy, f'MODE=static\nIFACE={prior["iface"]}\nADDRESS=10.0.2.15/24\n'
                         'GATEWAY=10.0.2.2\nDNS="10.0.2.3"\n')
        net.PROFILE.unlink()
    def fail_route(*args, **kwargs):
        if fault != 'save' and args[:3] == ('ip', 'route', 'replace') and '10.0.2.9' in args:
            raise OSError(fault)
        return run(*args, **kwargs)

    def fail_save(path, text, *args):
        save(path, text, *args)
        if fault == 'save' and path == net.PROFILE and '10.0.2.9' in text:
            raise OSError('save')

    net.run, net.save = fail_route, fail_save
    try:
        net.change(dict(prior, gateway='10.0.2.9', address='10.0.2.19/24', dns=['10.0.2.9']))
        raise AssertionError('missing fault')
    except OSError as exc:
        assert str(exc) == fault
    finally:
        net.run, net.save = run, save
    if fault == 'legacy':
        assert not net.PROFILE.exists()
        net.save(legacy, 'WIFI_SSID=Legacy\n')
        try:
            net.change(dict(prior, mode='dhcp'))
            raise AssertionError('unsafe legacy Wi-Fi change')
        except ValueError as exc:
            assert 'Wi-Fi' in str(exc)
        original_radio = net.radio
        original_wpa = net.WPA.stat()
        net.radio = lambda: prior['iface']
        try:
            net.select_saved('Home')
            raise AssertionError('unsafe saved network selection')
        except ValueError as exc:
            assert 'Ancien profil Wi-Fi' in str(exc)
            assert not net.PROFILE.exists()
            assert net.WPA.stat().st_ino == original_wpa.st_ino
        finally:
            net.radio = original_radio
        net.save(net.PROFILE, original.decode())
        legacy.unlink()
    assert net.PROFILE.read_bytes() == original
    assert '10.0.2.15/24' in net.output('ip', '-br', 'addr')
    assert 'default via 10.0.2.2' in net.output('ip', 'route')
    assert net.Path('/run/resolv.conf').read_text().strip() == 'nameserver 10.0.2.3'
    print('NETWORK_ROLLBACK_OK', fault)
