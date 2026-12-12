#!/bin/sh
# Guard CPU/Full defconfig divergence. The Full defconfig must be exactly
# the CPU defconfig plus a known, explicit Vulkan/Mesa delta. Anything else
# outside that allow-list is reported as an unintended divergence.
set -eu

PROJECT=$(cd "$(dirname "$0")/.." && pwd)
CPU="$PROJECT/configs/aios_cpu_x86_64_defconfig"
FULL="$PROJECT/configs/aios_full_x86_64_defconfig"

# Keep explicit Kconfig disables as well as assignments.
export LC_ALL=C
mkdir -p "$PROJECT/work"
WORK=$(mktemp -d "$PROJECT/work/verify-config.XXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
norm() { sed -n -e '/^BR2_[A-Za-z0-9_]*=/p' -e '/^# BR2_[A-Za-z0-9_]* is not set$/p' "$1" | sort; }
norm "$CPU" > "$WORK/cpu"
norm "$FULL" > "$WORK/full"

echo "== symbols only in FULL (expected: Vulkan/Mesa/LLVM/DRM only) =="
comm -13 "$WORK/cpu" "$WORK/full" > "$WORK/full-only"
cat "$WORK/full-only"

echo
echo "== symbols only in CPU (should be empty) =="
comm -23 "$WORK/cpu" "$WORK/full" > "$WORK/cpu-only"
cat "$WORK/cpu-only"

if [ -s "$WORK/cpu-only" ]; then
	echo "ERROR: Full removed or changed options from CPU." >&2
	exit 1
fi

if grep -vE '^BR2_PACKAGE_(LLAMACPP_VULKAN|LIBDRM|MESA3D(_[A-Z0-9_]+)?|VULKAN_[A-Z0-9_]+|HOST_SHADERC)=y$' "$WORK/full-only"; then
	echo "ERROR: Full added options outside the Vulkan allow-list." >&2
	exit 1
fi

echo
echo "verify-config: OK (Full == CPU + Vulkan delta)"
