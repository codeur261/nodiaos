"""Firefox interaction test against a local HTTP double, no external assets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading

page = Path('board/aios/overlay/usr/lib/nodia/web/index.html').read_bytes()
done = threading.Event()
requests = []


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, kind='text/html; charset=utf-8', status=200):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/':
            return self.reply(page)
        if self.path == '/passed':
            done.set()
            return self.reply(b'OK')
        if self.path != '/test':
            return self.reply(b'', status=404)
        self.reply(b"""<iframe src="/"></iframe><script>
        document.querySelector('iframe').onload = async function () {
          const node = id => this.contentDocument.getElementById(id);
          const submit = async content => {
            node('prompt').value = content;
            node('send').click();
            while (node('send').disabled) await new Promise(resolve => setTimeout(resolve, 25));
          };
          if (node('send').textContent !== 'Envoyer') return;
          node('lang').click();
          if (node('send').textContent !== 'Send') return;
          await submit('Once');
          if (node('status').textContent !== 'API key rejected.') return;
          node('key').value = 'test-only';
          await submit('Once');
          await submit('Again');
          const history = node('history');
          if (history.children.length !== 4 || history.querySelector('img')) return;
          if (!history.textContent.includes('<img>')) return;
          node('clear').click();
          if (!history.textContent) await fetch('/passed');
        };
        </script>""")

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            return self.reply(b'', status=404)
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.headers.get('Authorization') != 'Bearer test-only':
            return self.reply(b'{}', 'application/json', 401)
        requests.append(body['messages'])
        self.reply(b'{"choices":[{"message":{"content":"<img>"}}]}', 'application/json')


with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, tempfile.TemporaryDirectory(dir='work') as tmp:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = subprocess.Popen(['firefox', '--headless', '--no-remote', '--profile', str(Path(tmp).resolve()),
                                f'http://127.0.0.1:{server.server_port}/test'])
    try:
        assert done.wait(25), 'Browser scenario incomplete'
        assert requests == [[{'role': 'user', 'content': 'Once'}],
                            [{'role': 'user', 'content': 'Once'}, {'role': 'assistant', 'content': '<img>'},
                             {'role': 'user', 'content': 'Again'}]]
        print('Firefox: FR/EN, 401, authorization, two turns, literal HTML and reset OK')
    finally:
        browser.terminate()
        browser.wait(timeout=10)
        server.shutdown()
