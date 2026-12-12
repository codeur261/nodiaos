#!/usr/bin/env python3
"""Serve only the three public artifacts of a netboot build, never the checkout."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import shutil

parser = argparse.ArgumentParser()
parser.add_argument("--bind", type=ipaddress.IPv4Address, default="127.0.0.1")
parser.add_argument("--port", type=int, default=8090)
args = parser.parse_args()
base = Path(__file__).resolve().parents[1] / "images/netinstall"
allowed = {"/" + name: base / name for name in
           ("manifest.json", "vmlinuz", "initramfs.cpio.gz", "rootfs.squashfs")}
if not all(p.is_file() and not p.is_symlink() for p in allowed.values()):
    parser.error("Exécuter make netboot avant de démarrer le serveur.")
manifest = json.loads(allowed["/manifest.json"].read_text())


class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, send):
        path = allowed.get(self.path)
        if not path or path.is_symlink():
            self.send_error(404)
            return
        with path.open("rb") as stream:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.end_headers()
            if send:
                shutil.copyfileobj(stream, self.wfile, 256 * 1024)


with ThreadingHTTPServer((str(args.bind), args.port), Handler) as server:
    print(f"IAOs / Nodia Studio : {args.bind}:{args.port} | "
          f"{sum(manifest['sizes'].values()) / 1024**2:.1f} MiB | Ctrl+C", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
