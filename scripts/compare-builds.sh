#!/bin/sh
# Compare two clean builds for reproducibility.
# usage: compare-builds.sh <dirA> <dirB>
set -eu
A=${1:?dirA}
B=${2:?dirB}
[ -d "$A" ] && [ -d "$B" ] || { echo "dirs missing" >&2; exit 1; }

for f in bzImage rootfs.squashfs; do
	fa="$A/images/$f"
	fb="$B/images/$f"
	if [ -f "$fa" ] && [ -f "$fb" ]; then
		ha=$(sha256sum "$fa" | cut -d' ' -f1)
		hb=$(sha256sum "$fb" | cut -d' ' -f1)
		if [ "$ha" = "$hb" ]; then
			echo "IDENTICAL  $f"
		else
			echo "DIFFERENT  $f"
		fi
	else
		echo "MISSING    $f (one or both)"
	fi
done

echo
echo "Compare the AIOS bundles (vmlinuz, initramfs, squashfs):"
for f in vmlinuz initramfs.cpio.gz rootfs.squashfs; do
	fa="$A/images/aios/$f"
	fb="$B/images/aios/$f"
	[ -f "$fa" ] || { echo "MISSING $f in A"; continue; }
	[ -f "$fb" ] || { echo "MISSING $f in B"; continue; }
	ha=$(sha256sum "$fa" | cut -d' ' -f1)
	hb=$(sha256sum "$fb" | cut -d' ' -f1)
	[ "$ha" = "$hb" ] && echo "IDENTICAL  $f" || echo "DIFFERENT  $f"
done

echo
echo "Note: squashfs embeds build timestamps unless SOURCE_DATE_EPOCH is set."
echo "Re-run both builds with SOURCE_DATE_EPOCH fixed for a meaningful diff."