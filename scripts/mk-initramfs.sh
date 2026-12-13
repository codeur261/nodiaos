#!/bin/bash
# AIOS minimal initramfs: busybox + util-linux blkid + /init.
# No modules: boot-critical drivers are built into the AIOS kernel.
set -euo pipefail
export LC_ALL=C

TARGET_DIR=${1:?usage: mk-initramfs.sh TARGET_DIR OUTPUT [PROJECT_DIR]}
OUTPUT=${2:?usage: mk-initramfs.sh TARGET_DIR OUTPUT [PROJECT_DIR]}
PROJECT=${3:-$(cd "$(dirname "$0")/.." && pwd)}

mkdir -p "$PROJECT/work"
WORK=$(mktemp -d "$PROJECT/work/initramfs.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
ROOT="$WORK/root"
mkdir -p "$ROOT"/bin "$ROOT"/sbin "$ROOT"/dev "$ROOT"/proc "$ROOT"/sys \
	"$ROOT"/run "$ROOT"/tmp "$ROOT"/mnt/sys "$ROOT"/newroot "$ROOT"/lib \
	"$ROOT"/usr/bin "$ROOT"/usr/sbin "$ROOT"/etc
# The x86-64 loader searches /lib64; keep the target's library layout.
ln -s lib "$ROOT/lib64"

copy_lib() {
	local lib=$1 rel src dep dir
	case "$lib" in
		/*) rel=$lib ;;
		*) rel=/lib/$lib ;;
	esac
	[ -f "$ROOT$rel" ] && return 0
	src=""
	if [ "${lib#/}" != "$lib" ] && [ -f "$TARGET_DIR$lib" ]; then
		src="$TARGET_DIR$lib"
	else
		for dir in "$TARGET_DIR/lib" "$TARGET_DIR/usr/lib" "$TARGET_DIR/lib64" "$TARGET_DIR/usr/lib64"; do
			[ -d "$dir" ] || continue
			src=$(find -H "$dir" -maxdepth 2 -name "${lib##*/}" -print -quit)
			[ -z "$src" ] || break
		done
	fi
	[ -n "$src" ] || { echo "aios-initramfs: missing library $lib" >&2; return 1; }
	mkdir -p "$ROOT$(dirname "$rel")"
	cp -L "$src" "$ROOT$rel"
	for dep in $(readelf -d "$ROOT$rel" 2>/dev/null | \
			sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p'); do
		copy_lib "$dep"
	done
}

copy_elf() {
	local src=$1 rel interp dep
	rel=${src#"$TARGET_DIR"}
	[ -f "$ROOT$rel" ] && return 0
	mkdir -p "$ROOT$(dirname "$rel")"
	cp -L "$src" "$ROOT$rel"
	chmod 0755 "$ROOT$rel"
	interp=$(readelf -l "$src" 2>/dev/null | \
		sed -n 's/.*interpreter: \(.*\)\]/\1/p')
	[ -n "$interp" ] && copy_lib "$interp"
	for dep in $(readelf -d "$src" 2>/dev/null | \
			sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p'); do
		copy_lib "$dep"
	done
}

copy_elf "$TARGET_DIR/bin/busybox"
for a in sh mount umount mkdir sleep cat echo grep ls; do
	ln -sf busybox "$ROOT/bin/$a"
done
ln -sf ../bin/busybox "$ROOT/sbin/switch_root"
ln -sf ../bin/busybox "$ROOT/sbin/poweroff"
ln -sf ../bin/busybox "$ROOT/sbin/reboot"

BLKID=""
for p in usr/sbin/blkid sbin/blkid usr/bin/blkid bin/blkid; do
	if [ -x "$TARGET_DIR/$p" ]; then BLKID="$TARGET_DIR/$p"; break; fi
done
if [ -n "$BLKID" ]; then
	copy_elf "$BLKID"
else
	echo "aios-initramfs: util-linux blkid not found" >&2
	exit 1
fi

cp "$PROJECT/board/aios/initramfs-overlay/init" "$ROOT/init"
cp "$PROJECT/board/aios/overlay/etc/aios/logo" "$ROOT/logo"
if [ -n "${NET_MANIFEST:-}" ]; then
	for prog in bin/lsblk bin/grub-script-check bin/grub-editenv bin/grub-mkimage \
		sbin/grub-install sbin/grub-probe sbin/mke2fs sbin/mkfs.vfat sbin/e2fsck \
		usr/bin/python3 usr/sbin/sgdisk sbin/sfdisk sbin/mkswap; do
		copy_elf "$TARGET_DIR/$prog"
	done
	ln -s mke2fs "$ROOT/sbin/mkfs.ext4"
	for a in ifconfig ip udhcpc insmod; do ln -sf ../bin/busybox "$ROOT/sbin/$a"; done
	mkdir -p "$ROOT"/{usr/lib/nodia,etc/aios,root,var,drivers}
	cp -a "$TARGET_DIR"/usr/lib/python3.* "$ROOT/usr/lib/"
	# Extension modules are dlopen'ed; the interpreter's NEEDED list omits them.
	for dep in $(readelf -d "$TARGET_DIR"/usr/lib/python3.*/lib-dynload/*.so |
			sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | sort -u); do
		copy_lib "$dep"
	done
	cp -a "$TARGET_DIR/lib/grub" "$ROOT/lib/"
	cp "$TARGET_DIR"/etc/{group,passwd,mke2fs.conf} "$ROOT/etc/"
	ln -s ../proc/self/mounts "$ROOT/etc/mtab"
	ln -s ../run "$ROOT/var/run"
	cp "$TARGET_DIR/etc/aios/grub.template" "$ROOT/etc/aios/"
	cp "$PROJECT"/board/aios/overlay/usr/lib/nodia/{common,storage,disk_swap}.py "$ROOT/usr/lib/nodia/"
	cp "$PROJECT/board/aios/netboot/netboot.py" "$ROOT/usr/lib/nodia/"
	cp "$PROJECT"/board/aios/netboot/{init,dhcp} "$ROOT/"
	chmod 0755 "$ROOT/dhcp"
	cp "$NET_MANIFEST" "$ROOT/manifest.json"
	# BusyBox insmod only needs the ordered dependency closure.
	python3 - "$TARGET_DIR" "$ROOT" <<'PY'
import pathlib, shutil, sys
target, root = map(pathlib.Path, sys.argv[1:])
dep, = (target / "lib/modules").glob("*/modules.dep")
deps = dict(line.split(":", 1) for line in dep.read_text().splitlines())
copied = {}
def copy(path):
    if path in copied:
        return
    for child in deps[path].split():
        copy(child)
    copied[path] = "/drivers/" + pathlib.Path(path).name
    shutil.copyfile(dep.parent / path, root / copied[path][1:])
for path in deps:
    if path.startswith(("kernel/drivers/net/ethernet/", "kernel/drivers/net/usb/")):
        copy(path)
(root / "drivers.list").write_text("".join(p+"\n" for p in copied.values()))
PY
fi
chmod 0755 "$ROOT/init"

mkdir -p "$(dirname "$OUTPUT")"
MAIN="$WORK/main-initramfs.gz"
( cd "$ROOT" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible --quiet | gzip -9n ) > "$MAIN"

# Early microcode: an uncompressed cpio prepended to the (compressed) initrd,
# per Documentation/arch/x86/microcode.rst. The kernel scans
# kernel/x86/microcode/{GenuineIntel,AuthenticAMD}.bin before the rootfs.
UCODE="$WORK/ucode"
mkdir -p "$UCODE/kernel/x86/microcode"
HAVE_UCODE=0
if [ -d "$TARGET_DIR/lib/firmware/intel-ucode" ]; then
	if cat "$TARGET_DIR"/lib/firmware/intel-ucode/* > "$UCODE/kernel/x86/microcode/GenuineIntel.bin" 2>/dev/null; then
		HAVE_UCODE=1
	fi
fi
if [ -d "$TARGET_DIR/lib/firmware/amd-ucode" ]; then
	if cat "$TARGET_DIR"/lib/firmware/amd-ucode/microcode_amd*.bin > "$UCODE/kernel/x86/microcode/AuthenticAMD.bin" 2>/dev/null; then
		HAVE_UCODE=1
	fi
fi
if [ "$HAVE_UCODE" = 1 ]; then
	( cd "$UCODE" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible --quiet ) > "$WORK/ucode.cpio"
	cat "$WORK/ucode.cpio" "$MAIN" > "$OUTPUT"
else
	cp "$MAIN" "$OUTPUT"
fi
echo "aios-initramfs: $(du -h "$OUTPUT" | cut -f1) -> $OUTPUT"
