#!/bin/sh
set -eu
out=$1
test -s "$out/.config"
python3 scripts/check-models.py
image="$out/images/aios/rootfs.squashfs"
files=$(unsquashfs -l "$image")
if grep -qx 'BR2_PACKAGE_LLAMACPP_VULKAN=y' "$out/.config"; then
    for lib in ggml-vulkan vulkan_intel vulkan_radeon vulkan; do
        printf '%s\n' "$files" | grep -Eq "^squashfs-root/usr/(bin|lib)/lib${lib}\\.so(\\.[0-9]+)*$" ||
            { echo "Assemblage bloqué : lib${lib} absente du SquashFS" >&2; exit 1; }
    done
fi
fail() { echo "Assemblage bloqué : $1" >&2; exit 1; }
for module in CMake CMakeDetermineCCompiler CMakeTestCCompiler CMakeCInformation; do
    printf '%s\n' "$files" | grep -Eq "^squashfs-root/usr/share/cmake-[0-9.]+/Modules/$module\\.cmake$" ||
        fail "module CMake absent : $module"
done
for module in zlib _ssl _hashlib pyexpat; do
    printf '%s\n' "$files" | grep -Eq "^squashfs-root/usr/lib/python3\\.[0-9]+/lib-dynload/$module\\..*\\.so$" ||
        fail "module Python absent : $module (reconfigurer python3)"
done
for helper in __pip-runner__.py _vendor/pyproject_hooks/_in_process/_in_process.py; do
    printf '%s\n' "$files" | grep -Fq "/site-packages/pip/$helper" ||
        fail "script pip absent : $helper (réinstaller python-pip)"
done
if printf '%s\n' "$files" | grep -Eiq '/(S[0-9]+gateway|ollama|gateway\.pyc?|gateway\.cpython-[^/]+\.pyc)$'; then
    fail "ancienne passerelle ou moteur supplémentaire présent"
fi
while IFS= read -r entry; do
    path=${entry#squashfs-root/}
    case "$path" in
        usr/lib/nodia/*.py)
            test -f "board/aios/overlay/$path" || fail "module IAOs inattendu : $path"
            unsquashfs -cat "$image" "$path" | cmp - "board/aios/overlay/$path" ||
                fail "module IAOs différent : $path" ;;
        etc/init.d/S*|etc/inittab|etc/init.d/rcS)
            script=$(unsquashfs -cat "$image" "$path") || fail "lecture impossible : $path"
            if printf '%s\n' "$script" | grep -Eiq 'ollama|gateway\.py|11434'; then
                fail "référence à une ancienne passerelle : $path"
            fi ;;
    esac
done <<EOF
$files
EOF
for src in board/aios/overlay/usr/lib/nodia/*.py; do
    path=${src#board/aios/overlay/}
    printf '%s\n' "$files" | grep -Fxq "squashfs-root/$path" || fail "module IAOs absent : $path"
done
for path in usr/sbin/nft etc/init.d/S35nftables usr/bin/openssl usr/bin/links \
            usr/bin/cmake usr/lib/aios/mt86plus usr/bin/app usr/bin/keyboard \
            usr/bin/unshare usr/bin/setpriv \
            usr/share/zoneinfo/posix/Etc/UTC usr/share/zoneinfo/posix/Europe/Paris \
            opt/aios-sdk/sysroot/usr/lib/libc_nonshared.a \
            opt/aios-sdk/sysroot/usr/lib/libpthread.a; do
    unsquashfs -l "$image" "$path" | grep -Fxq "squashfs-root/$path" || fail "$path absent"
done
for pair in aios-installer:usr/sbin/aios-setup aios-hwdetect:usr/sbin/aios-hwdetect \
            aios-runtime:etc/init.d/S90aios-runtime; do
    path=${pair#*:}
    unsquashfs -cat "$image" "$path" | cmp - "package/${pair%%:*}/files/${path##*/}" ||
        fail "script IAOs périmé : $path"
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
# CFG is a mount point. No deployed profiles, credentials or host keys belong here.
if printf '%s\n' "$files" | grep -Eq '^squashfs-root/(cfg/.+|etc/ssh/ssh_host_.*_key(\.pub)?|etc/machine-id)$'; then
    fail 'données CFG, identité machine ou clés hôtes présentes dans l’image'
fi
