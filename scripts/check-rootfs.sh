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
image="$out/images/aios/rootfs.squashfs"
fail() { echo "Assemblage bloqué : $1" >&2; exit 1; }
for path in usr/sbin/nft etc/init.d/S35nftables usr/bin/openssl usr/share/zoneinfo/posix/Etc/UTC \
            usr/lib/nodia/gateway.py etc/init.d/S89gateway opt/aios-sdk/sysroot/usr/lib/libc_nonshared.a \
            opt/aios-sdk/sysroot/usr/lib/libpthread.a; do
    unsquashfs -l "$image" "$path" | grep -Fxq "squashfs-root/$path" || fail "$path absent"
done
access=$(unsquashfs -lln "$image" usr/bin/sudo etc/sudoers etc/shadow)
for rule in '-rwsr-xr-x usr/bin/sudo' '-r--r----- etc/sudoers' '-rw------- etc/shadow'; do
    printf '%s\n' "$access" | awk -v mode="${rule% *}" -v path="squashfs-root/${rule#* }" \
        '$1 == mode && $2 == "0/0" && $NF == path {found=1} END {exit !found}' ||
        fail "absence ou permissions : $rule"
done
for file in etc/sudoers etc/ssh/sshd_config etc/nftables.conf usr/lib/nodia/web/index.html; do
    unsquashfs -cat "$image" "$file" | cmp - "board/aios/overlay/$file" ||
        fail "politique d’accès différente : $file"
done
unsquashfs -cat "$image" etc/shadow | awk -F: '
    $1 == "admin" || $1 == "aios" || $1 == "root" {
        if ($2 != "*") exit 1
        seen[$1]++
    }
    END {if (seen["admin"] != 1 || seen["aios"] != 1 || seen["root"] != 1) exit 1}
' || fail 'comptes absents ou mots de passe non verrouillés'
unsquashfs -cat "$image" etc/passwd | awk -F: '
    $1 == "admin" && $7 == "/bin/sh" {admin=$3}
    $1 == "aios" && $7 == "/usr/sbin/nologin" {engine=$3}
    END {exit !(admin > 0 && engine > 0 && admin != engine)}
' || fail 'séparation admin / moteur'
