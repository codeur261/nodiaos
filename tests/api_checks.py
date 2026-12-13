"""Offline TLS and API checks inside the disposable guest. No key in argv."""
import json
from pathlib import Path
import subprocess

cfg = Path('/cfg/aios')
keys = (cfg / 'api.key').read_text().splitlines()
assert len(set(keys)) == len(keys) == 2
for name in ('api.key', 'api.pem'):
    assert (cfg / name).stat().st_mode & 0o777 == 0o600
base = 'https://10.0.2.15:8080'
curl = ['curl', '--noproxy', '*', '-s', '--max-time', '30']
assert subprocess.run([*curl, '-o', '/dev/null', base + '/health']).returncode == 60
curl += ['--cacert', str(cfg / 'api.crt'), '-w', '\n%{http_code}']


def check(path, token, expected, body=None):
    request = [*curl, '-H', '@-', base + path]
    if body is not None:
        request += ['--json', json.dumps(body)]
    header = ('Authorization: Bearer ' + token + '\n').encode() if token else b''
    result = subprocess.check_output(request, input=header)
    data, code = result.rsplit(b'\n', 1)
    assert int(code) == expected, (path, code)
    return data


check('/v1/models', None, 401)
assert b'Nodia Studio' in check('/', None, 200)
chat = {'messages': [{'role': 'user', 'content': 'Once'}], 'max_tokens': 3, 'stream': False}
check('/v1/chat/completions', None, 401, chat)
reply = json.loads(check('/v1/chat/completions', keys[0], 200, chat))
assert reply['choices'][0]['message']['role'] == 'assistant'
assert reply['usage']['completion_tokens'] == 3
print('WEB_CHAT_OK')
check('/metrics', 'invalid', 401)
for key in keys:
    assert json.loads(check('/v1/models', key, 200))['data']
    result = json.loads(check('/v1/completions', key, 200,
                              {'prompt': 'Once', 'max_tokens': 2, 'temperature': 0}))
    assert result['usage']['completion_tokens'] == 2
print('HTTPS_KEYS_OK: untrusted certificate rejected; 401/200 and OpenAI completions')
