#!/bin/bash
# AIOS disk image assembler (reference image for QEMU validation).
#
# Builds a GPT disk with six partitions and installs GRUB for BIOS and UEFI:
#   1 BIOS_BOOT (ef02)  2 ESP (ef00, FAT32)  3 SYS_A (8300, ext4)
#   4 SYS_B (8300)      5 CFG (8300)         6 DATA (8300)
#
# The reference image uses fixed PARTUUIDs / FS UUIDs. Filesystem timestamps
# and the bootloader still need a reproducibility check. The installer will use
# machine-specific UUIDs on AIOS itself.
#
# Uses host tools (mkfs.*, sgdisk, grub-install, losetup) and is run with
# sudo for loop device handling. This is a build-time step only.

set -euo pipefail

PROJECT=$(cd "$(dirname "$0")/.." && pwd)
BINARIES_DIR="${1:-$PROJECT/output-cpu/images/aios}"
OUTDIR="${2:-$PROJECT/images}"

# ---- deterministic UUIDs (reference image) ----
PUID_BIOS="4ea56c10-0001-49aa-8b5f-0f1000000001"
PUID_ESP="4ea56c10-0002-49aa-8b5f-0f1000000002"
PUID_SYSA="4ea56c10-0003-49aa-8b5f-0f1000000003"
PUID_SYSB="4ea56c10-0004-49aa-8b5f-0f1000000004"
PUID_CFG="4ea56c10-0005-49aa-8b5f-0f1000000005"
PUID_DATA="4ea56c10-0006-49aa-8b5f-0f1000000006"

FSUUID_SYSA="5ea56c10-0003-49aa-8b5f-0f1000000003"
FSUUID_SYSB="5ea56c10-0004-49aa-8b5f-0f1000000004"
FSUUID_CFG="5ea56c10-0005-49aa-8b5f-0f1000000005"
FSUUID_DATA="5ea56c10-0006-49aa-8b5f-0f1000000006"

KERNEL="$BINARIES_DIR/vmlinuz"
INITRD="$BINARIES_DIR/initramfs.cpio.gz"
SQUASH="$BINARIES_DIR/rootfs.squashfs"
for f in "$KERNEL" "$INITRD" "$SQUASH"; do
	[ -s "$f" ] || { echo "missing or empty artefact: $f" >&2; exit 1; }
done

# ---- slot size from measured artefacts + margin ----
BASE_BYTES=$(du -sb "$KERNEL" "$INITRD" "$SQUASH" | awk '{s+=$1} END{print s}')
SLOT_BYTES=$(( BASE_BYTES * 2 + 64*1024*1024 ))
SLOT_MB=$(( SLOT_BYTES / 1024 / 1024 + 32 ))
DATA_MB=20480
CFG_MB=256
ESP_MB=128

mkdir -p "$OUTDIR" "$PROJECT/work"
WORK=$(mktemp -d "$PROJECT/work/disk.XXXXXX")
LOOP=
cleanup() {
	if mountpoint -q "$WORK/mnt"; then
		sudo -n umount "$WORK/mnt" || return
	fi
	if [ -n "$LOOP" ]; then
		sudo -n losetup -d "$LOOP" || return
	fi
	rm -rf -- "$WORK"
}
trap cleanup EXIT

echo "AIOS make-disk: slot=$SLOT_MB MiB, ESP=$ESP_MB MiB, CFG=$CFG_MB MiB, DATA=$DATA_MB MiB"
echo "AIOS make-disk: workdir $WORK"

# ---- partition images ----
mkdir -p "$WORK/sys_a/boot" "$WORK/sys_b/boot" "$WORK/cfg/aios" "$WORK/cfg/ssh" \
	"$WORK/data/models" "$WORK/data/logs" "$WORK/data/import"

cp "$KERNEL" "$WORK/sys_a/boot/vmlinuz"
cp "$INITRD" "$WORK/sys_a/boot/initramfs.cpio.gz"
cp "$SQUASH" "$WORK/sys_a/boot/rootfs.squashfs"
cp "$KERNEL" "$WORK/sys_b/boot/vmlinuz"
cp "$INITRD" "$WORK/sys_b/boot/initramfs.cpio.gz"
cp "$SQUASH" "$WORK/sys_b/boot/rootfs.squashfs"

manifest() { # slot dir
	cat > "$1/manifest.json" <<EOF
{
  "slot": "$2",
  "kernel": "boot/vmlinuz",
  "initramfs": "boot/initramfs.cpio.gz",
  "rootfs": "boot/rootfs.squashfs",
  "sha256": {
    "vmlinuz": "$(sha256sum "$1/boot/vmlinuz" | cut -d' ' -f1)",
    "initramfs.cpio.gz": "$(sha256sum "$1/boot/initramfs.cpio.gz" | cut -d' ' -f1)",
    "rootfs.squashfs": "$(sha256sum "$1/boot/rootfs.squashfs" | cut -d' ' -f1)"
  }
}
EOF
}
manifest "$WORK/sys_a" "A"
manifest "$WORK/sys_b" "B"

mkfs_ext4() { # img label fsuuid rootdir
	mkfs.ext4 -q -L "$2" -U "$3" -d "$4" "$1"
}

truncate -s "${SLOT_MB}M" "$WORK/sys_a.ext4"
truncate -s "${SLOT_MB}M" "$WORK/sys_b.ext4"
truncate -s "${CFG_MB}M" "$WORK/cfg.ext4"
truncate -s "${DATA_MB}M" "$WORK/data.ext4"
mkfs_ext4 "$WORK/sys_a.ext4" AIOS_SYS  "$FSUUID_SYSA" "$WORK/sys_a"
mkfs_ext4 "$WORK/sys_b.ext4" AIOS_SYSB "$FSUUID_SYSB" "$WORK/sys_b"
mkfs_ext4 "$WORK/cfg.ext4"  AIOS_CFG  "$FSUUID_CFG"  "$WORK/cfg"
mkfs_ext4 "$WORK/data.ext4" AIOS_DATA "$FSUUID_DATA" "$WORK/data"

# ESP (FAT32)
truncate -s "${ESP_MB}M" "$WORK/esp.vfat"
mkfs.vfat -F 32 -i A1050002 -n AIOS_ESP "$WORK/esp.vfat" >/dev/null
mmd -i "$WORK/esp.vfat" ::/EFI ::/EFI/BOOT ::/boot ::/boot/grub
sed \
  -e "s/SYS_A_FS_UUID/$FSUUID_SYSA/g" -e "s/SYS_B_FS_UUID/$FSUUID_SYSB/g" \
  -e "s/SYS_A_PARTUUID/$PUID_SYSA/g" -e "s/SYS_B_PARTUUID/$PUID_SYSB/g" \
  -e "s/CFG_PARTUUID/$PUID_CFG/g" -e "s/DATA_PARTUUID/$PUID_DATA/g" \
  -e "s/ESP_PARTUUID/$PUID_ESP/g" \
  "$PROJECT/board/aios/grub.cfg" > "$WORK/grub.cfg"
grub-script-check "$WORK/grub.cfg"
mcopy -i "$WORK/esp.vfat" "$WORK/grub.cfg" ::/boot/grub/grub.cfg
if [ -f "$BINARIES_DIR/mt86plus" ]; then
	mcopy -i "$WORK/esp.vfat" "$BINARIES_DIR/mt86plus" ::/boot/mt86plus
fi

# ---- assemble GPT (fixed sizes) ----
TOTAL_MB=$(( 1 + ESP_MB + SLOT_MB + SLOT_MB + CFG_MB + DATA_MB + 8 ))
truncate -s "${TOTAL_MB}M" "$WORK/aios.img"

sgdisk \
  -U 4ea56c10-0000-49aa-8b5f-0f1000000000 \
  -n 1:2048:+1M         -t 1:ef02 -u 1:"$PUID_BIOS" -c 1:BIOS_BOOT \
  -n 2:0:+"${ESP_MB}"M  -t 2:ef00 -u 2:"$PUID_ESP"  -c 2:ESP \
  -n 3:0:+"${SLOT_MB}"M -t 3:8300 -u 3:"$PUID_SYSA" -c 3:SYS_A \
  -n 4:0:+"${SLOT_MB}"M -t 4:8300 -u 4:"$PUID_SYSB" -c 4:SYS_B \
  -n 5:0:+"${CFG_MB}"M  -t 5:8300 -u 5:"$PUID_CFG"  -c 5:CFG \
  -n 6:0:+"${DATA_MB}"M -t 6:8300 -u 6:"$PUID_DATA" -c 6:DATA \
  "$WORK/aios.img" >/dev/null

# Opt in only for legacy BIOSes requiring a non-standard active protective MBR.
if [ "${AIOS_LEGACY_MBR_BOOT:-0}" = 1 ]; then
	python3 - "$WORK/aios.img" <<'PY'
import sys
path = sys.argv[1]
with open(path, "r+b") as f:
    f.seek(446)                       # first MBR partition entry (0x1BE)
    entry = bytearray(f.read(16))
    if len(entry) != 16 or entry[4] != 0xEE:
        sys.exit("protective MBR entry not found")
    if entry[0] != 0x80:
        f.seek(446)
        f.write(b"\x80")
PY
fi

dd_part() {
	local offset capacity geometry
	geometry=$(sfdisk --json "$WORK/aios.img" | python3 -c '
import json, sys
table = json.load(sys.stdin)["partitiontable"]
part = next(p for p in table["partitions"] if p["name"] == sys.argv[1])
print(part["start"] * table["sectorsize"], part["size"] * table["sectorsize"])
' "$2")
	read -r offset capacity <<< "$geometry"
	[ "$(stat -c %s "$1")" -eq "$capacity" ] || {
		echo "Image size does not match partition $2: $1" >&2
		return 1
	}
	dd if="$1" of="$WORK/aios.img" bs=1M conv=notrunc,sparse oflag=seek_bytes seek="$offset" status=none
}
dd_part "$WORK/esp.vfat"   ESP

# ---- install GRUB (BIOS core.img in BIOS_BOOT, UEFI loader on ESP) ----
LOOP=$(sudo -n losetup -f --show -P "$WORK/aios.img")

mkdir -p "$WORK/mnt"
sudo -n mount "${LOOP}p2" "$WORK/mnt"

sudo -n grub-install --target=i386-pc --recheck --boot-directory="$WORK/mnt/boot" "$LOOP" \
	2>&1 | sed 's/^/  [bios] /'
sudo -n grub-install --target=x86_64-efi --recheck --removable --no-nvram \
	--efi-directory="$WORK/mnt" --boot-directory="$WORK/mnt/boot" \
	2>&1 | sed 's/^/  [efi]  /'

sudo -n umount "$WORK/mnt"
sudo -n losetup -d "$LOOP"
LOOP=
sudo -n udevadm settle --timeout=15
[[ -z $(sudo -n losetup -j "$WORK/aios.img") ]] || { echo "Image still attached" >&2; exit 1; }
# Keep ext4 invisible to desktop automounters while GRUB needs the loop.
dd_part "$WORK/sys_a.ext4" SYS_A
dd_part "$WORK/sys_b.ext4" SYS_B
dd_part "$WORK/cfg.ext4"   CFG
dd_part "$WORK/data.ext4"  DATA
sgdisk --verify "$WORK/aios.img"

mv "$WORK/aios.img" "$OUTDIR/aios.img"
sha256sum "$OUTDIR/aios.img" > "$OUTDIR/aios.img.sha256"
echo "AIOS make-disk: $OUTDIR/aios.img ($(du -h "$OUTDIR/aios.img" | cut -f1))"
ls -lh "$OUTDIR/aios.img"
