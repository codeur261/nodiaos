################################################################################
#
# aios-runtime
#
################################################################################

AIOS_RUNTIME_VERSION = 0.1.0
AIOS_RUNTIME_SITE = $(BR2_EXTERNAL_AIOS_PATH)/package/aios-runtime/files
AIOS_RUNTIME_SITE_METHOD = local
AIOS_RUNTIME_LICENSE = MIT

define AIOS_RUNTIME_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/aios-runtime \
		$(TARGET_DIR)/usr/sbin/aios-runtime
	$(INSTALL) -D -m 0755 $(@D)/S90aios-runtime \
		$(TARGET_DIR)/etc/init.d/S90aios-runtime
endef

$(eval $(generic-package))
