AIOS_NATIVE_SDK_VERSION = 0.1.0
AIOS_NATIVE_SDK_SITE = $(BR2_EXTERNAL_AIOS_PATH)/package/aios-native-sdk/files
AIOS_NATIVE_SDK_SITE_METHOD = local
AIOS_NATIVE_SDK_DEPENDENCIES = clang binutils openssl zlib

define AIOS_NATIVE_SDK_INSTALL_TARGET_CMDS
	$(@D)/install-sdk "$(TARGET_DIR)" "$(STAGING_DIR)" "$(HOST_DIR)" \
		"$(TARGET_CC)" "$(GNU_TARGET_NAME)" "$(CLANG_VERSION_MAJOR)"
endef

$(eval $(generic-package))
