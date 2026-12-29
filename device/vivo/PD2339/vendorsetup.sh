export FOX_BUILD_DEVICE=PD2339
export FOX_BUILD_TYPE=Alpha
export FOX_AB_DEVICE=1
export FOX_VENDOR_BOOT_RECOVERY=1
export FOX_USE_MISANS_FONTS=1

# 1260x2800 (20:9) -> logical 1080x2400 gives exact 1.1667x uniform scaling
export OF_SCREEN_H=2400
export OF_STATUS_H=100
export OF_STATUS_INDENT_LEFT=56
export OF_STATUS_INDENT_RIGHT=56
export OF_CLOCK_POS=2

if [ -f "$(gettop)/device/vivo/PD2339/stock/vendor_boot.img" ]; then
    export FOX_REFERENCE_VENDOR_BOOT_IMAGE="$(gettop)/device/vivo/PD2339/stock/vendor_boot.img"
fi
