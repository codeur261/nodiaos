#!/bin/sh
# Audit compiled ELF artifacts for CPU feature requirements.
# Reports the highest required x86-64 feature level found, and flags any
# use of -march=native indicators (impossible to detect directly, but we
# report the GNU property / build flags of key libraries).
#
# usage: audit-isa.sh [path]   (default: output-cpu/target)
set -eu
ROOT=${1:-output-cpu/target}
[ -d "$ROOT" ] || { echo "no such dir: $ROOT" >&2; exit 1; }

if ! command -v readelf >/dev/null; then
	echo "readelf not available" >&2
	exit 1
fi

echo "== x86-64 GNU property (feature level) sample =="
# The x86 ISA needed is stored in .note.gnu.property as X86_FEATURE_1.
# 1=baseline(x86-64), 2=v2, 3=v3, 4=v4.
found=0
for f in $(find "$ROOT" -type f -executable 2>/dev/null | head -200); do
	note=$(readelf -n "$f" 2>/dev/null | grep -A1 'x86 feature' | grep -oE 'IBS:|SHSTK:|x86-64 [a-z0-9]*' || true)
	n=$(readelf -n "$f" 2>/dev/null | sed -n 's/.*x86 ISA needed: \(.*\)/\1/p' | head -1)
	[ -n "$n" ] && echo "$n $f" && : $((found=found+1))
	[ "$found" -ge 20 ] && break
done

echo
echo "== llama.cpp binaries and CPU dispatch =="
find "$ROOT" -path '*llama*' -type f 2>/dev/null | head -20
echo
echo "== searching for AVX/AVX2 string leaks is NOT a proof of requirement =="
echo "audit-isa: reported GNU property levels above (if any). Baseline = x86-64."
echo "Confirm runtime behaviour on a no-AVX CPU in step C (QEMU)."