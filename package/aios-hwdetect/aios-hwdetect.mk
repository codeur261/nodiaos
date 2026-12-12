################################################################################
#
# aios-hwdetect
#
################################################################################

AIOS_HWDETECT_VERSION = 0.1.0
AIOS_HWDETECT_SITE = $(BR2_EXTERNAL_AIOS_PATH)/package/aios-hwdetect/files
AIOS_HWDETECT_SITE_METHOD = local
AIOS_HWDETECT_LICENSE = MIT

define AIOS_HWDETECT_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/aios-hwdetect \
		$(TARGET_DIR)/usr/sbin/aios-hwdetect
endef

$(eval $(generic-package))
