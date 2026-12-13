"""Exercise the real curl transfer and resume on local HTTPS only."""
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from fixture_gguf import create

sys.path.insert(0, 'board/aios/overlay/usr/lib/nodia')
with patch.object(Path, 'read_text', return_value='{}'):
    import models


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = FILES[self.path]
        requested = self.headers.get('Range')
        requests.append((self.path, requested))
        start = int(requested[6:-1]) if requested else 0
        self.send_response(206 if requested else 200)
        if requested:
            self.send_header('Content-Range', f'bytes {start}-{len(body)-1}/{len(body)}')
        self.send_header('Content-Length', str(len(body) - start))
        self.end_headers()
        self.wfile.write(body[start:])


with tempfile.TemporaryDirectory(dir='work') as directory, HTTPServer(('127.0.0.1', 0), Handler) as server:
    root = Path(directory).resolve()
    cert, key = root / 'cert.pem', root / 'key.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                    '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1',
                    '-keyout', key, '-out', cert], check=True, stderr=subprocess.DEVNULL)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    os.environ.update(CURL_CA_BUNDLE=str(cert), NO_PROXY='*', no_proxy='*')
    models.DATA = root
    models.MODELS = root / 'models'
    models.MODELS.mkdir()
    models.RATE = root / 'rate'
    create(root / 'fixture.gguf')
    data = (root / 'fixture.gguf').read_bytes()
    projector = data[:4096]
    FILES = {'/test.gguf': data, '/projector.gguf': projector}
    digest = hashlib.sha256(data).hexdigest()
    projector_digest = hashlib.sha256(projector).hexdigest()
    base = f'https://127.0.0.1:{server.server_port}'
    models.CATALOG['test'] = dict(file='test.gguf', bytes=len(data), sha256=digest,
                                  url=base + '/test.gguf')
    models.CATALOG['vision'] = dict(
        file='vision.gguf', bytes=len(data), sha256=digest, url=base + '/test.gguf',
        mmproj=dict(file='vision.mmproj.gguf', bytes=len(projector),
                    sha256=projector_digest, url=base + '/projector.gguf'))
    dest = models.MODELS / 'test.gguf'
    part = root / 'downloads' / (digest + '.part')
    part.parent.mkdir()
    requests = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with patch('builtins.input', return_value='oui'):
            models.RATE.write_text('16\n')
            part.write_bytes(data[:32768])
            start = time.monotonic()
            models.pull('test')
            elapsed = time.monotonic() - start
            assert requests == [('/test.gguf', 'bytes=32768-')] and dest.read_bytes() == data and not part.exists()
            # curl limits sustained speed, not individual socket reads.
            # Allow 10% for initial buffering over at least 12 seconds.
            average = (len(data) - 32768) / elapsed / 1024
            assert (len(data) - 32768) >= 12 * 16384 and average <= 16 * 1.10, average
            dest.unlink()
            models.RATE.write_text('0\n')
            models.pull('test')
            assert requests[-1] == ('/test.gguf', None) and dest.read_bytes() == data
            print(f'HTTPS resume 16 KiB/s: {len(data)-32768} bytes in {elapsed:.2f}s, '
                  f'{average:.2f} KiB/s; full transfer and SHA256 OK')
            requests.clear()
            with patch('builtins.input', return_value='oui') as answer:
                models.pull('vision')
                assert answer.call_count == 1, answer.call_count
            assert (models.MODELS / 'vision.gguf').read_bytes() == data
            assert (models.MODELS / 'vision.mmproj.gguf').read_bytes() == projector
            assert models.companion(models.MODELS / 'vision.gguf').name == 'vision.mmproj.gguf'
            assert sorted(requests) == [('/projector.gguf', None), ('/test.gguf', None)]
            print('Vision catalogue: model and mmproj transferred, hashes and companion name OK')
    finally:
        server.shutdown()
