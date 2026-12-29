export FOX_BUILD_DEVICE=PD2339
export FOX_BUILD_TYPE=Alpha
export FOX_AB_DEVICE=1
export FOX_VENDOR_BOOT_RECOVERY=1
export OF_SCREEN_H=2800

if [ -f "$(gettop)/device/vivo/PD2339/stock/vendor_boot.img" ]; then
    export FOX_REFERENCE_VENDOR_BOOT_IMAGE="$(gettop)/device/vivo/PD2339/stock/vendor_boot.img"
fi
