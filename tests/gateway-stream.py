"""Verify NDJSON framing when the upstream breaks after the first token."""
import http.client
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import multiprocessing
from pathlib import Path
import socket
import sys
import tempfile
import threading

sys.path.insert(0, 'board/aios/overlay/usr/lib/nodia')
import gateway


class Upstream(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'data: {"choices":[{"text":"First","finish_reason":null}]}\n\n')
        if request['prompt'] == 'error':
            self.wfile.write(b'data: {"error":{"code":503}}\n\n')


def serve(listener, folder):
    gateway.RUN = Path(folder)
    gateway.ACTIVE = gateway.RUN / 'missing'
    sys.argv = ['gateway.py', str(listener.fileno())]
    gateway.serve()


with tempfile.TemporaryDirectory() as folder, HTTPServer(('127.0.0.1', 0), Upstream) as upstream, \
        socket.create_server(('127.0.0.1', 0)) as listener:
    port = listener.getsockname()[1]
    (Path(folder) / 'port').write_text(str(upstream.server_port))
    child = multiprocessing.get_context('fork').Process(target=serve, args=(listener, folder))
    child.start()
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    try:
        with ExitStack() as clients:
            for _ in range(2):
                pending = []
                for _slot in range(4):
                    client = clients.enter_context(socket.create_connection(('127.0.0.1', port), timeout=5))
                    client.sendall(b'GET /unsupported HTTP/1.1\r\nHost: localhost:11434\r\n')
                    pending.append(client)
                with socket.create_connection(('127.0.0.1', port), timeout=5) as excess:
                    # No request bytes: a fifth admitted handler would wait for
                    # a request line; the bounded server closes immediately.
                    assert excess.recv(1) == b''
                for client in pending:
                    client.sendall(b'\r\n')
                    with http.client.HTTPResponse(client) as reply:
                        reply.begin()
                        assert reply.status == 404
                        assert json.loads(reply.read())['error'] == 'Unsupported endpoint'
            print('Two rounds: four slow clients served, fifth refused, slots released')
        for prompt in ('error', 'disconnect'):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            conn.request('POST', '/api/generate', json.dumps({'model': 'fixture', 'prompt': prompt}),
                         {'Host': 'localhost:11434'})
            reply = conn.getresponse()
            assert reply.status == 200 and reply.getheader('Content-Type') == 'application/x-ndjson'
            first, last = map(json.loads, reply.read().splitlines())
            assert first['response'] == 'First' and not first['done'] and 'error' in last
            conn.close()
            print(prompt, 'one HTTP response, two valid NDJSON records')
    finally:
        child.terminate()
        child.join()
        upstream.shutdown()
