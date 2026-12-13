#!/bin/bash
# Exercise the packaged interpreter, helpers and dependencies without host tools.
set -euo pipefail
image=${1:-output-cpu/images/aios/rootfs.squashfs}
tmp=$(mktemp -d "$PWD/work/apps.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
sha256sum "$image"
unsquashfs -no-progress -processors 2 -d "$tmp/root" "$image" bin sbin lib lib64 usr etc tmp dev proc
bwrap --unshare-all --die-with-parent --ro-bind "$tmp/root" / \
    --dev /dev --proc /proc --tmpfs /tmp --clearenv --setenv HOME /tmp \
    --setenv PATH /usr/bin:/bin --chdir /tmp /bin/sh -es <<'GUEST'
python3 -I -c 'import zlib, ssl, hashlib, pyexpat, unicodedata; print(ssl.OPENSSL_VERSION)'
python3 -m venv /tmp/venv
/tmp/venv/bin/python -m pip --version
mkdir py node
cd /tmp/py
printf '%s\n' 'from setuptools import setup' \
    'setup(name="iaosfixture",version="1.0",py_modules=["iaosfixture"])' > setup.py
echo 'print("SDK-Python-OK")' > iaosfixture.py
python3 -m pip install --no-index --no-build-isolation --prefix /tmp/stage .
python3 -I /tmp/stage/lib/python*/site-packages/iaosfixture.py
cd /tmp/node
echo '{"name":"iaosfixture","version":"1.0.0","private":true}' > package.json
npm install --offline --no-bin-links --omit=dev --no-audit --no-fund
node -e 'console.log("SDK-Node-OK")'
GUEST
