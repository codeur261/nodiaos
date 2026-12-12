#!/bin/sh
# Buildroot post-build: generic image hygiene, no machine-specific secrets.
set -eu
TARGET_DIR="$1"
install -m 0644 "$(dirname "$0")/grub.cfg" "$TARGET_DIR/etc/aios/grub.template"

mkdir -p "$TARGET_DIR"/cfg "$TARGET_DIR"/data/models "$TARGET_DIR"/data/logs \
	"$TARGET_DIR"/etc/aios "$TARGET_DIR"/run/sshd

# Host keys are generated at first boot on CFG, never baked into images.
rm -f "$TARGET_DIR"/etc/ssh/ssh_host_* 2>/dev/null || true
rm -f "$TARGET_DIR"/etc/machine-id 2>/dev/null || true
chmod 0440 "$TARGET_DIR/etc/sudoers"
ln -sfn /run/localtime "$TARGET_DIR/etc/localtime"
ln -sfn /run/timezone "$TARGET_DIR/etc/timezone"

# Writable resolver: root filesystem is read-only.
rm -f "$TARGET_DIR"/etc/resolv.conf 2>/dev/null || true
ln -sfn /run/resolv.conf "$TARGET_DIR"/etc/resolv.conf

# Single dispatcher for console shortcuts and offline help.
for cmd in accueil aide help menu config ai chat model lang status doctor os pkg wifi net monitor api engine update cpu gpu ram disk usb sshctl services logs dev hardware install-os; do
	ln -sfn nodia "$TARGET_DIR/usr/bin/$cmd"
done
