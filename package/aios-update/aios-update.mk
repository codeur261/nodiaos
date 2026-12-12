################################################################################
#
# aios-update
#
################################################################################

AIOS_UPDATE_VERSION = 0.1.0
AIOS_UPDATE_SITE = $(BR2_EXTERNAL_AIOS_PATH)/package/aios-update/files
AIOS_UPDATE_SITE_METHOD = local
AIOS_UPDATE_LICENSE = MIT

define AIOS_UPDATE_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/aios-update \
		$(TARGET_DIR)/usr/sbin/aios-update
endef

$(eval $(generic-package))
