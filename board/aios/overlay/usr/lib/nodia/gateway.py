"""Optional loopback Ollama protocol adapter for the current llama-server."""
import datetime
import json
import os
from pathlib import Path
import pwd
import re
import resource
import select
import signal
import socket
import subprocess
import sys

sys.path.insert(0, '/usr/lib/nodia')
from common import CFG, RUN, mounted, require, root, save, tr
from sharing import ACTIVE, endpoint

ENABLED = CFG / 'ollama.enabled'
PID = RUN / 'ollama.pid'
ADDRESS = ('127.0.0.1', 11434)
URL = 'http://127.0.0.1:11434'


def running():
    if PID.is_file():
        try:
            pid = int(PID.read_text())
            with os.fdopen(os.pidfd_open(pid), 'rb') as handle:
                cmd = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
                if cmd[1:3] == [b'-I', os.fsencode(__file__)]:
                    return os.dup(handle.fileno())
        except (OSError, ValueError):
            pass
    return None


def control(args):
    root()
    mounted(CFG.parent)
    require(args in ([], ['on'], ['off'], ['boot']), 'Voir aide api', 'See help api')
    if args == ['boot'] and not ENABLED.exists():
        return
    fd = running()
    if fd is not None:
        with os.fdopen(fd, 'rb') as handle:
            if args == ['off']:
                signal.pidfd_send_signal(handle.fileno(), signal.SIGTERM)
                poll = select.poll()
                poll.register(handle, select.POLLIN)
                require(poll.poll(3000), 'Arrêt incomplet', 'Incomplete shutdown')
                PID.unlink(missing_ok=True)
            else:
                print('ON', URL)
                return
    if args == ['off']:
        ENABLED.unlink(missing_ok=True)
    if not args or args == ['off']:
        print('OFF')
        return
    from profiles import config
    require(config()[0]['port'] != ADDRESS[1], 'Port 11434 déjà utilisé', 'Port 11434 already used')
    account = pwd.getpwnam('aios')
    with socket.create_server(ADDRESS) as listener:
        proc = subprocess.Popen(['/usr/bin/python3', '-I', __file__, str(listener.fileno())],
                                pass_fds=(listener.fileno(),), start_new_session=True,
                                user=account.pw_uid, group=account.pw_gid, extra_groups=[],
                                cwd='/', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        try:
            require(select.select([proc.stdout], [], [], 8)[0] and proc.stdout.readline() == b'OK\n',
                    'Passerelle indisponible', 'Gateway unavailable')
            save(PID, str(proc.pid))
            if args == ['on']:
                save(ENABLED, '1\n')
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            proc.stdout.close()
    print('ON', URL)


def serve():
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Server(ThreadingHTTPServer):
        slots = threading.BoundedSemaphore(4)

        def process_request(self, request, address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, address)
            except BaseException:
                self.slots.release()
                raise

        def process_request_thread(self, request, address):
            try:
                super().process_request_thread(request, address)
            finally:
                self.slots.release()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.streaming = False
            self.request.settimeout(15)
            super().setup()

        def log_message(self, *args):
            pass

        def reply(self, code, body, stream=False):
            if self.streaming:
                self.write(body)
                return
            self.send_response(code)
            self.send_header('Content-Type', 'application/x-ndjson' if stream else 'application/json')
            self.end_headers()
            self.streaming = stream
            self.write(body)

        def write(self, data):
            self.wfile.write(json.dumps(data).encode() + b'\n')

        def do_GET(self):
            try:
                self.route()
            except (ValueError, TypeError, KeyError, IndexError, RecursionError):
                self.reply(400, {'error': 'Invalid request'})
            except (OSError, subprocess.SubprocessError):
                self.reply(503, {'error': 'Model unavailable'})

        do_POST = do_GET

        def route(self):
            if self.headers.get('Host') not in ('localhost:11434', '127.0.0.1:11434') or 'Origin' in self.headers:
                return self.reply(403, {'error': 'Local clients only'})
            path = self.path.split('?')[0]
            chat = path == '/api/chat'
            if (self.command, path) not in (('GET', '/api/tags'), ('GET', '/api/ps'),
                                            ('POST', '/api/chat'), ('POST', '/api/generate')):
                return self.reply(404, {'error': 'Unsupported endpoint'})
            port = int((RUN / 'port').read_text())
            if port == ADDRESS[1]:
                return self.reply(503, {'error': 'Port conflict'})
            base, tls = endpoint(port)
            curl = ['curl', '-q', '--noproxy', '*', '-sS', '--max-time', '120', *tls]
            auth = None
            if ACTIVE.exists():
                token = self.headers.get('Authorization', '')
                if not re.fullmatch(r'Bearer [a-f0-9]{64}', token):
                    return self.reply(401, {'error': 'API key required'})
                auth = ('Authorization: ' + token + '\n').encode()
                curl.extend(['-H', '@-'])
            if self.command == 'GET':
                result = json.loads(subprocess.check_output([*curl, base + '/v1/models'], input=auth))
                if 'error' in result:
                    return self.reply(401, {'error': 'Access denied'})
                return self.reply(200, {'models': [dict(name=m['id'], model=m['id']) for m in result['data']]})
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 1048576 or 'Transfer-Encoding' in self.headers:
                return self.reply(413, {'error': 'Expected a JSON body up to 1 MiB'})
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict) or not isinstance(body.get('options', {}), dict):
                raise ValueError
            stream = body.get('stream', True)
            model = body['model']
            if not isinstance(stream, bool) or not isinstance(model, str):
                raise ValueError
            payload = dict(stream=stream, model=model)
            if chat:
                payload['messages'] = body['messages']
                if not isinstance(payload['messages'], list) or not all(
                        isinstance(m, dict) and isinstance(m.get('content'), str)
                        and m.get('role') in ('system', 'user', 'assistant') for m in payload['messages']):
                    raise ValueError
            else:
                payload['prompt'] = body['prompt']
                if not isinstance(payload['prompt'], str):
                    raise ValueError
            for key, value in body.get('options', {}).items():
                if key in ('num_predict', 'temperature', 'top_p', 'top_k', 'seed'):
                    payload['max_tokens' if key == 'num_predict' else key] = value
            target = '/v1/chat/completions' if chat else '/v1/completions'
            with os.fdopen(os.memfd_create('request'), 'w+b') as buf:
                buf.write(json.dumps(payload).encode())
                buf.seek(0)
                cmd = [*curl, '-N', '--json', f'@/proc/self/fd/{buf.fileno()}', base + target]
                with subprocess.Popen(cmd, pass_fds=(buf.fileno(),), stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE) as proc:
                    try:
                        proc.stdin.write(auth or b'')
                        proc.stdin.close()
                        self.forward(proc.stdout, chat, stream, model)
                    finally:
                        if proc.poll() is None:
                            proc.kill()

        def forward(self, source, chat, stream, model):
            started = False
            for line in source if stream else [source.read()]:
                if stream and not line.strip():
                    continue
                if stream and line.startswith(b'data:'):
                    line = line[5:].strip()
                    if line == b'[DONE]':
                        break
                item = json.loads(line)
                if 'error' in item:
                    code = item['error'].get('code', 400)
                    return self.reply(code if code in (400, 401, 404, 503) else 400, {'error': 'Request rejected'})
                choice = item['choices'][0]
                done = not stream or choice.get('finish_reason') is not None
                chunk = dict(model=model, done=done, created_at=datetime.datetime.now(datetime.UTC).isoformat())
                if chat:
                    message = choice['delta' if stream else 'message']
                    chunk['message'] = dict(role='assistant', content=message.get('content') or '')
                else:
                    chunk['response'] = choice['text']
                if started:
                    self.write(chunk)
                else:
                    self.reply(200, chunk, stream)
                    started = True
                if done:
                    return
            self.reply(502, {'error': 'Incomplete response' if started else 'Empty response'})

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # Keep four thread stacks within the address-space ceiling alongside
    # Python, shared libraries and glibc's allocator arenas.
    threading.stack_size(1024 * 1024)
    resource.setrlimit(resource.RLIMIT_AS, (128 << 20, 128 << 20))
    with Server(ADDRESS, Handler, bind_and_activate=False) as server:
        server.socket.close()
        server.socket = socket.socket(fileno=int(sys.argv[1]))
        print('OK', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    serve()
