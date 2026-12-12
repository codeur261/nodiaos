################################################################################
#
# aios-installer
#
################################################################################

AIOS_INSTALLER_VERSION = 0.1.0
AIOS_INSTALLER_SITE = $(BR2_EXTERNAL_AIOS_PATH)/package/aios-installer/files
AIOS_INSTALLER_SITE_METHOD = local
AIOS_INSTALLER_LICENSE = MIT

define AIOS_INSTALLER_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/aios-install \
		$(TARGET_DIR)/usr/sbin/aios-install
	$(INSTALL) -D -m 0755 $(@D)/aios-setup \
		$(TARGET_DIR)/usr/sbin/aios-setup
endef

$(eval $(generic-package))
