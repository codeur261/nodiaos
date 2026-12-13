#!/bin/sh
# Buildroot post-build: generic image hygiene, no machine-specific secrets.
set -eu
TARGET_DIR="$1"
# Console PATH searches /bin before /usr/bin; the BusyBox applet lacks
# --reuid, --regid and --clear-groups. Use the same tool in both paths.
test -x "$TARGET_DIR/usr/bin/setpriv"
ln -sfn ../usr/bin/setpriv "$TARGET_DIR/bin/setpriv"
# Buildroot removes *.cmake files after TARGET_FINALIZE_HOOKS. Restore only
# the native CMake runtime modules from the matching target source tree.
for marker in "$TARGET_DIR"/usr/share/cmake-*/Modules/CMake.cmake.ctest; do
	[ -f "$marker" ] || continue
	dir=${marker%/Modules/*}
	set -- "$BUILD_DIR/${dir##*/}".*/Modules
	[ "$#" -eq 1 ] && [ -f "$1/CMake.cmake" ] || exit 1
	cp -a "$1/." "$dir/Modules/"
done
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
for cmd in accueil aide help menu config ai chat model lang status doctor os pkg wifi net monitor api engine update cpu gpu ram disk usb sshctl services logs dev hardware keyboard app version install-os; do
	ln -sfn nodia "$TARGET_DIR/usr/bin/$cmd"
done
