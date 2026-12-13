include $(sort $(wildcard $(BR2_EXTERNAL_AIOS_PATH)/package/*/*.mk))

# pip runs these two helpers by filename; .pyc alone is insufficient.
ifeq ($(BR2_PACKAGE_PYTHON_PIP),y)
KEEP_PYTHON_PY_FILES += \
	usr/lib/python$(PYTHON3_VERSION_MAJOR)/site-packages/pip/__pip-runner__.py \
	usr/lib/python$(PYTHON3_VERSION_MAJOR)/site-packages/pip/_vendor/pyproject_hooks/_in_process/_in_process.py
endif

# Buildroot's CTest package removes the target cmake executable after install.
# Restore it from the cross-build, not HOST_DIR, before stripping the rootfs.
ifeq ($(BR2_PACKAGE_CMAKE_CTEST),y)
define AIOS_CMAKE_TO_TARGET
	$(INSTALL) -m 0755 -D $(CMAKE_DIR)/bin/cmake $(TARGET_DIR)/usr/bin/cmake
endef
TARGET_FINALIZE_HOOKS += AIOS_CMAKE_TO_TARGET
endif

# memtest86 (Buildroot installs it only to BINARIES_DIR, not target). Expose it
# in the rootfs so `install-os` can copy it onto the target ESP (H13). Its
# .stamp_images_installed is a prerequisite of target-finalize, so the binary
# is available here.
ifeq ($(BR2_PACKAGE_MEMTEST86),y)
define AIOS_MEMTEST_TO_TARGET
	$(INSTALL) -m 0755 -D $(BINARIES_DIR)/mt86plus \
		$(TARGET_DIR)/usr/lib/aios/mt86plus
endef
TARGET_FINALIZE_HOOKS += AIOS_MEMTEST_TO_TARGET
endif
