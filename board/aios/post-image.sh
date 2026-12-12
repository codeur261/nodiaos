#!/bin/sh
# Buildroot post-image: assemble AIOS artefacts in $BINARIES_DIR/aios.
# Called by Buildroot with BINARIES_DIR, TARGET_DIR, HOST_DIR in the
# environment. Arguments are the POST_IMAGE_SCRIPT_ARGS (may be empty).
set -eu

PROJECT=$(cd "$(dirname "$0")/../.." && pwd)
OUT="$BINARIES_DIR/aios"
mkdir -p "$OUT"

cp "$BINARIES_DIR/bzImage" "$OUT/vmlinuz"
cp "$BINARIES_DIR/rootfs.squashfs" "$OUT/rootfs.squashfs"

"$PROJECT/scripts/mk-initramfs.sh" "$TARGET_DIR" "$OUT/initramfs.cpio.gz" "$PROJECT"

ls -lh "$OUT"
echo "AIOS artefacts ready in $OUT"