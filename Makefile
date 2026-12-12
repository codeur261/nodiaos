BUILDROOT_DIR := $(CURDIR)/buildroot
EXTERNAL_DIR  := $(CURDIR)
DL_DIR        := $(CURDIR)/dl
OUT_CPU       := $(CURDIR)/output-cpu
OUT_FULL      := $(CURDIR)/output-full
JOBS          ?= $(shell nproc)

BR_MAKE = $(MAKE) -C $(BUILDROOT_DIR) BR2_EXTERNAL=$(EXTERNAL_DIR) BR2_DL_DIR=$(DL_DIR)

.PHONY: all cpu full defconfig-cpu defconfig-full menuconfig-cpu menuconfig-full \
	clean-cpu clean-full distclean disk live netboot serve run-cpu run-bios run-uefi help

all: cpu

cpu:
	$(BR_MAKE) O=$(OUT_CPU) aios_cpu_x86_64_defconfig
	$(BR_MAKE) O=$(OUT_CPU) -j$(JOBS)

full:
	$(BR_MAKE) O=$(OUT_FULL) aios_full_x86_64_defconfig
	$(BR_MAKE) O=$(OUT_FULL) -j$(JOBS)

defconfig-cpu:
	$(BR_MAKE) O=$(OUT_CPU) aios_cpu_x86_64_defconfig

defconfig-full:
	$(BR_MAKE) O=$(OUT_FULL) aios_full_x86_64_defconfig

menuconfig-cpu:
	$(BR_MAKE) O=$(OUT_CPU) menuconfig
	$(BR_MAKE) O=$(OUT_CPU) savedefconfig

menuconfig-full:
	$(BR_MAKE) O=$(OUT_FULL) menuconfig
	$(BR_MAKE) O=$(OUT_FULL) savedefconfig

clean-cpu:
	$(BR_MAKE) O=$(OUT_CPU) clean

clean-full:
	$(BR_MAKE) O=$(OUT_FULL) clean

check-rootfs:
	@sh scripts/check-rootfs.sh output-cpu

.PHONY: check-rootfs
disk: check-rootfs
	./scripts/make-disk.sh output-cpu/images/aios images

live netboot: check-rootfs
	python3 scripts/make-media.py $@

serve:
	python3 scripts/serve-install.py $(if $(IP),--bind $(IP),)

run-bios:
	./scripts/run-qemu.sh --bios

run-uefi:
	./scripts/run-qemu.sh --uefi

help:
	@echo "make cpu        build CPU-only image"
	@echo "make full       build CPU+Vulkan image"
	@echo "make disk       assemble bootable GPT disk image (needs sudo)"
	@echo "make live       create Live USB installer (needs sudo)"
	@echo "make netboot    create small network installer USB (needs sudo)"
	@echo "make serve IP=...  serve installation files over LAN on port 8090"
	@echo "make run-bios   boot image in QEMU (BIOS)"
	@echo "make run-uefi   boot image in QEMU (UEFI)"
