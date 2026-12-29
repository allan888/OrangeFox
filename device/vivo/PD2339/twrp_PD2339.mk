$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)
$(call inherit-product, vendor/twrp/config/common.mk)

PRODUCT_NAME := twrp_PD2339
PRODUCT_DEVICE := PD2339
PRODUCT_BRAND := iQOO
PRODUCT_MODEL := iQOO Neo9 Pro
PRODUCT_MANUFACTURER := vivo
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_BUILD_VENDOR_BOOT_IMAGE := true
PRODUCT_BUILD_BOOT_IMAGE := false
PRODUCT_BUILD_RECOVERY_IMAGE := true

PRODUCT_PROPERTY_OVERRIDES += \
    ro.vendor.vivo.product.model=PD2339 \
    ro.vivo.product.model=PD2339 \
    ro.hardware.kmsetkey=trustonic \
    ro.hardware.gatekeeper=trustonic \
    ro.vendor.mtk_trustonic_tee_support=1 \
    ro.crypto.volume.filenames_mode=aes-256-cts \
    ro.crypto.metadata_init_delete_all_keys.enabled=true
