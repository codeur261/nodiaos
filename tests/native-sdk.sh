#!/bin/bash
# Build the SDK in a disposable tree and run only IAOs tools and libraries.
set -euo pipefail
out=$(realpath "${1:-output-cpu}")
tmp=$(mktemp -d "$PWD/work/sdk.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
cc="$out/host/bin/x86_64-buildroot-linux-gnu-gcc"
triple=$("$cc" -dumpmachine)
clang=$(basename "$(readlink -f "$out/staging/usr/bin/clang")")
package/aios-native-sdk/files/install-sdk "$tmp" "$out/staging" "$out/host" "$cc" "$triple" "${clang#clang-}"
sha256sum "$tmp"/opt/aios-sdk/{bin/clang,sysroot/usr/lib/libc_nonshared.a}
args=()
for driver in cc c++ clang clang++; do
    args+=(--ro-bind "$tmp/usr/bin/$driver" "/usr/bin/$driver")
done
bwrap --unshare-all --die-with-parent --ro-bind "$out/target" / \
    --ro-bind "$tmp/opt/aios-sdk" /opt/aios-sdk "${args[@]}" \
    --dev /dev --proc /proc --tmpfs /tmp --clearenv --setenv HOME /tmp \
    --setenv PATH /usr/bin:/bin --chdir /tmp /bin/sh -es <<'GUEST'
cc --version
cat >sample.c <<'C'
#include <math.h>
#include <stdio.h>
int main(int argc, char **argv) {
    printf("C sqrt=%g\n", sqrt(argc + 3.0));
    return 0;
}
C
cc -Wall sample.c -lm -o sample
./sample | grep -Fx 'C sqrt=2'
cat >sample.cpp <<'CPP'
#include <iostream>
#include <stdexcept>
#include <thread>
int main() {
    int answer = 0;
    std::thread worker([&]{answer = 42;});
    worker.join();
    try { throw std::runtime_error("OK"); }
    catch (const std::exception &error) { std::cout << error.what() << " " << answer << "\n"; }
}
CPP
c++ -Wall -std=c++17 -pthread sample.cpp -o sample-cxx
./sample-cxx | grep -Fx 'OK 42'
cat >libs.c <<'C'
#include <openssl/ssl.h>
#include <zlib.h>
#include <stdio.h>
int main(void) {
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx || zlibVersion()[0] != ZLIB_VERSION[0]) return 1;
    SSL_CTX_free(ctx);
    puts("OpenSSL + zlib OK");
}
C
cc libs.c -lssl -lcrypto -lz -o libs
./libs
node --version
npm --version
git --version
python3 --version
GUEST
