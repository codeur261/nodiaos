################################################################################
#
# llamacpp - llama.cpp pinned build for AIOS
#
################################################################################

LLAMACPP_VERSION = v1.1.1
LLAMACPP_SITE = $(call github,ggml-org,llama.cpp,$(LLAMACPP_VERSION))
LLAMACPP_LICENSE = MIT
LLAMACPP_LICENSE_FILES = LICENSE
LLAMACPP_INSTALL_STAGING = YES
LLAMACPP_DEPENDENCIES = openssl

LLAMACPP_CONF_OPTS = \
	-DCMAKE_BUILD_TYPE=Release \
	-DBUILD_SHARED_LIBS=ON \
	-DGGML_NATIVE=OFF \
	-DGGML_BACKEND_DL=ON \
	-DGGML_CPU_ALL_VARIANTS=ON \
	-DLLAMA_BUILD_TESTS=OFF \
	-DLLAMA_BUILD_EXAMPLES=OFF \
	-DLLAMA_BUILD_SERVER=ON \
	-DLLAMA_BUILD_UI=OFF \
	-DLLAMA_USE_PREBUILT_UI=OFF \
	-DLLAMA_BUILD_TOOLS=ON \
	-DLLAMA_OPENSSL=ON \
	-DLLAMA_CURL=OFF

ifeq ($(BR2_GCC_ENABLE_OPENMP),y)
LLAMACPP_CONF_OPTS += -DGGML_OPENMP=ON
else
LLAMACPP_CONF_OPTS += -DGGML_OPENMP=OFF
endif

ifeq ($(BR2_PACKAGE_LLAMACPP_VULKAN),y)
LLAMACPP_DEPENDENCIES += vulkan-loader vulkan-headers spirv-headers
LLAMACPP_CONF_OPTS += -DGGML_VULKAN=ON -DVulkan_GLSLC_EXECUTABLE=/usr/bin/glslc
else
LLAMACPP_CONF_OPTS += -DGGML_VULKAN=OFF
endif

$(eval $(cmake-package))
