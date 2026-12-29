#!/system/bin/sh
# PD2339 decryption preparation (Trustonic MobiCore + KeyMint 3.0 + Gatekeeper AIDL)

mode="$1"
[ -z "$mode" ] && mode="all"

do_early() {
    # Ensure permissive mode so recovery-context HALs can register with servicemanager
    setenforce 0 2>/dev/null || true

    # Fix stock platform VINTF manifest version (7.0 -> 4.0 for Android 12 libvintf)
    # and move device-type fragments out of framework manifest dir
    if [ -f /system/etc/vintf/manifest.xml ]; then
        sed -i 's/version="7.0"/version="4.0"/g' /system/etc/vintf/manifest.xml 2>/dev/null || true
    fi
    for xml in android.hardware.health-service.example.xml android.hardware.boot-service.mtk.xml; do
        if [ -f "/system/etc/vintf/manifest/$xml" ]; then
            mv "/system/etc/vintf/manifest/$xml" "/vendor/etc/vintf/manifest/$xml" 2>/dev/null || true
        fi
    done
    # Remove unused HIDL boot@1.1/1.2 manifests so vold cp_needsCheckpoint()
    # does not block forever waiting on a crash-looping HIDL boot HAL.
    rm -f /vendor/etc/vintf/manifest/android.hardware.boot@1.1.xml \
          /vendor/etc/vintf/manifest/android.hardware.boot@1.2.xml

    mkdir -p /vendor_dec /mnt/vendor/persist

    # Mount persist for Trustonic mcRegistry (--P1 /mnt/vendor/persist/mcRegistry)
    pdev="/dev/block/by-name/persist"
    i=0
    while [ ! -e "$pdev" ] && [ $i -lt 50 ]; do
        sleep 0.1
        i=$((i + 1))
    done
    if [ -e "$pdev" ]; then
        mount -t ext4 -o rw,noatime,nosuid,nodev "$pdev" /mnt/vendor/persist 2>/dev/null || \
            mount -o rw,noatime,nosuid,nodev "$pdev" /mnt/vendor/persist 2>/dev/null
        mkdir -p /mnt/vendor/persist/mcRegistry
        chmod 0771 /mnt/vendor/persist /mnt/vendor/persist/mcRegistry
    fi

    # Match running ROM OS version & security patch level for KeyMint/Keystore2
    osver=$(getprop ro.boot.vb.system.os_version)
    syspatch=$(getprop ro.boot.vb.system.security_patch)
    venpatch=$(getprop ro.boot.vb.vendor.security_patch)
    [ -z "$osver" ] && osver="16"
    [ -z "$syspatch" ] && syspatch="${venpatch:-2026-08-01}"
    [ -z "$venpatch" ] && venpatch="$syspatch"

    if [ -x /system/bin/resetprop ]; then
        resetprop ro.build.version.release "$osver"
        resetprop ro.build.version.release_or_codename "$osver"
        resetprop ro.build.version.security_patch "$syspatch"
        resetprop ro.vendor.build.security_patch "$venpatch"
        resetprop ro.vendor.vivo.product.model PD2339
        resetprop ro.vivo.product.model PD2339
    fi
}

do_mount() {
    slot=$(getprop ro.boot.slot_suffix)
    [ -z "$slot" ] && slot="_a"
    vdev="/dev/block/mapper/vendor${slot}"

    i=0
    while [ ! -e "$vdev" ] && [ $i -lt 200 ]; do
        sleep 0.1
        i=$((i + 1))
    done

    if [ -e "$vdev" ]; then
        mkdir -p /vendor_dec
        mount -t erofs -o ro "$vdev" /vendor_dec 2>/dev/null || mount -o ro "$vdev" /vendor_dec 2>/dev/null
        if [ -d /vendor_dec/app ] && [ ! -e /vendor/app ]; then
            ln -s /vendor_dec/app /vendor/app
        fi
        # Refresh vendor security patch from vendor build.prop if vb prop was absent
        if [ -z "$(getprop ro.boot.vb.vendor.security_patch)" ] && [ -r /vendor_dec/build.prop ] && [ -x /system/bin/resetprop ]; then
            vp=$(grep '^ro.vendor.build.security_patch=' /vendor_dec/build.prop | head -n 1 | cut -d= -f2)
            [ -n "$vp" ] && resetprop ro.vendor.build.security_patch "$vp"
        fi
        setprop vendor.pd2339.decrypt.ready 1
    fi
}

case "$mode" in
    early) do_early ;;
    mount) do_mount ;;
    *) do_early; do_mount ;;
esac
exit 0
