#!/bin/sh
# Build AIOS. Usage: scripts/build.sh [cpu|full]
set -eu
VARIANT=${1:-cpu}
PROJECT=$(cd "$(dirname "$0")/.." && pwd)
BR="$PROJECT/buildroot"
DL="$PROJECT/dl"

case "$VARIANT" in
	cpu) OUT="$PROJECT/output-cpu"; DEFCONFIG=aios_cpu_x86_64_defconfig ;;
	full) OUT="$PROJECT/output-full"; DEFCONFIG=aios_full_x86_64_defconfig ;;
	*) echo "usage: $0 [cpu|full]"; exit 1 ;;
esac

JOBS=${JOBS:-$(nproc)}
make -C "$BR" O="$OUT" BR2_EXTERNAL="$PROJECT" BR2_DL_DIR="$DL" "$DEFCONFIG"
make -C "$BR" O="$OUT" BR2_EXTERNAL="$PROJECT" BR2_DL_DIR="$DL" -j"$JOBS"
