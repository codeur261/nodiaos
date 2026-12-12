#!/bin/sh
# Boot AIOS in QEMU using TCG.
# Note: this host has no KVM (/dev/kvm absent): TCG emulation, slow but functional.
set -eu

PROJECT=$(cd "$(dirname "$0")/.." && pwd)
MODE=bios
RAM=4096
SMP=2
CPU=qemu64
SSH_PORT=2222
DISK="$PROJECT/images/aios.img"
EXTRA=
USB=no
API_FWD=

while [ $# -gt 0 ]; do
	case "$1" in
		--bios) MODE=bios ;;
		--uefi) MODE=uefi ;;
		--ram) RAM=${2:?missing RAM in MiB}; shift ;;
		--smp) SMP=${2:?missing vCPU count}; shift ;;
		--cpu) CPU=${2:?missing QEMU CPU model}; shift ;;
		--ssh-port) SSH_PORT=${2:?missing host SSH port}; shift ;;
		--disk) DISK=${2:?missing disk image path}; shift ;;
		--test-disk) EXTRA=${2:?missing test disk image path}; shift ;;
		--usb) USB=yes ;;
		--api-port)
			case "${2:-}" in ''|*[!0-9]*) exit 1 ;; esac
			API_FWD=",hostfwd=tcp:127.0.0.1:$2-:8080"
			shift ;;
		*) echo "usage: $0 [--bios|--uefi] [--ram MiB] [--smp N] [--cpu MODEL] [--ssh-port PORT] [--disk FILE] [--test-disk FILE]" >&2; exit 1 ;;
	esac
	shift
done

[ -f "$DISK" ] || { echo "No disk image at $DISK" >&2; exit 1; }

set -- -accel tcg -cpu "$CPU" -m "$RAM" -smp "$SMP" -machine q35 \
	-display none -serial mon:stdio \
	-netdev "user,id=net0,hostfwd=tcp:127.0.0.1:$SSH_PORT-:22$API_FWD" \
	-device virtio-net-pci,netdev=net0

if [ "$USB" = yes ]; then
	set -- "$@" -device qemu-xhci -drive "file=$DISK,format=raw,if=none,id=stick,readonly=on" \
		-device usb-storage,drive=stick,bootindex=1
else
	set -- "$@" -drive "file=$DISK,format=raw,if=virtio"
fi

if [ -n "$EXTRA" ]; then
	[ -f "$EXTRA" ] || exit 1
	set -- "$@" -drive "file=$EXTRA,format=raw,if=virtio"
fi
if [ "$MODE" = uefi ]; then
	CODE=/usr/share/OVMF/OVMF_CODE_4M.fd
	VARS_SRC=/usr/share/OVMF/OVMF_VARS_4M.fd
	[ -r "$CODE" ] && [ -r "$VARS_SRC" ] || { echo "OVMF firmware or variables template not found" >&2; exit 1; }
	# Use a fresh copy-on-write store so prior boots cannot supply an NVRAM entry.
	set -- "$@" -drive "if=pflash,format=raw,readonly=on,file=$CODE" \
		-drive "if=pflash,format=raw,snapshot=on,file=$VARS_SRC"
fi

exec qemu-system-x86_64 "$@"
