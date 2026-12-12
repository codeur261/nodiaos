#!/bin/sh
set -eu
out=$1
test -s "$out/.config"
if grep -qx 'BR2_PACKAGE_LLAMACPP_VULKAN=y' "$out/.config"; then
    files=$(unsquashfs -l "$out/images/aios/rootfs.squashfs")
    for lib in ggml-vulkan vulkan_intel vulkan_radeon vulkan; do
        printf '%s\n' "$files" | grep -Eq "^squashfs-root/usr/(bin|lib)/lib${lib}\\.so(\\.[0-9]+)*$" ||
            { echo "Assemblage bloqué : lib${lib} absente du SquashFS" >&2; exit 1; }
    done
fi
