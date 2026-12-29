#!/usr/bin/env bash
# Run only in the dedicated WSL checkout created for PD2339.
set -eo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
work=$HOME/pd2339-fox
export PATH="$work/tools:$PATH"
cd "$work/src"
test -d .repo
test "$(pwd -P)" = "$work/src"
exec 9>"$work/build.lock"
flock -n 9 || exit 2
if [ ! -f "$work/base-ready" ]; then
    repo sync -c -j4 --no-clone-bundle --no-tags --fail-fast
    touch "$work/base-ready"
fi
# Follow OrangeFox sync 12.1, keeping replaced checkout directories as backups.
apply_fox_patch() {
    local patchfile="$work/patch-$2.diff"
    sed 's/\r$//' "$here/sync/patches/patch-$2-fox_12.1.diff" > "$patchfile"
    if patch --silent --dry-run --batch --forward -d "$1" -p1 < "$patchfile"; then
        patch --batch --forward -d "$1" -p1 < "$patchfile"
    else
        patch --dry-run --batch --reverse -d "$1" -p1 < "$patchfile"
    fi
}
apply_fox_patch build manifest
apply_fox_patch system system
apply_fox_patch vendor/twrp vendor-twrp
install_fox_project() {
    local target=$1 url=https://gitlab.com/OrangeFox/$2.git branch=$3
    if [ -d "$target/.git" ] && [ "$(git -C "$target" remote get-url origin 2>/dev/null)" = "$url" ]; then
        return
    fi
    local backup="$work/original/$target"
    mkdir -p "$(dirname "$backup")" "$(dirname "$target")"
    if [ -e "$target" ]; then
        test ! -e "$backup"
        mv -T "$target" "$backup"
    fi
    git clone --depth=1 -b "$branch" "$url" "$target"
}
install_fox_project system/update_engine system/update_engine fox_12.1
install_fox_project system/vold system/vold fox_12.1
install_fox_project external/zstd external/zstd fox_12.1
install_fox_project bootable/recovery bootable/Recovery fox_12.1
install_fox_project vendor/recovery vendor/recovery main
# Without MTP this translation unit loses its indirect AID_MEDIA_RW declaration.
pm=bootable/recovery/partitionmanager.cpp
if ! grep -qF '<private/android_filesystem_config.h>' "$pm"; then
    sed -i '/^#include <stdio.h>/a #include <private/android_filesystem_config.h>' "$pm"
fi
python3 "$here/patch_vold_gk_aidl.py" system/vold/Decrypt.cpp
sed -i 's/IBootControl::getService()/IBootControl::tryGetService()/g' system/vold/Checkpoint.cpp
sed -i 's/gr_blit(finalImage->GetResource(), 0, 0, mRenderW, mRenderH,/gr_blit(finalImage->GetResource(), 0, 0, finalImage->GetWidth(), finalImage->GetHeight(),/g' bootable/recovery/gui/battery.cpp
python3 "$here/port.py"
python3 "$here/roundtrip.py" system/tools/mkbootimg/mkbootimg.py
tree=device/vivo/PD2339
mkdir -p "$tree/stock"
rsync -rt "$here/$tree/" "$tree/"
sed -i 's/\r$//' "$tree/vendorsetup.sh" \
    "$tree/recovery.fstab" \
    "$tree/recovery/root/system/etc/twrp.flags" \
    "$tree/recovery/root/init.recovery.mt6989.rc" \
    "$tree/recovery/root/init.recovery.touch.rc" \
    "$tree/recovery/root/system/etc/init/vtsthp.rc" \
    "$tree/recovery/root/system/bin/prepdecrypt.sh"
chmod 755 "$tree/recovery/root/system/bin/vts_app_recovery" \
    "$tree/recovery/root/vendor/bin/vtsthp" \
    "$tree/recovery/root/system/bin/prepdecrypt.sh"
cp "$here/../vendor_boot.img" "$tree/stock/vendor_boot.img"
export LC_ALL=C ALLOW_MISSING_DEPENDENCIES=true
set +e
set +o pipefail
source build/envsetup.sh
type lunch >/dev/null && type m >/dev/null || exit 1
source "$tree/vendorsetup.sh"
lunch twrp_PD2339-eng || exit 1
m -j4 adbd vendorbootimage || exit 1
set -eo pipefail
fragment="$ANDROID_PRODUCT_OUT/obj/PACKAGING/vendor_ramdisk_fragments_intermediates/recovery.cpio.lz4"
python3 "$here/roundtrip.py" system/tools/mkbootimg/mkbootimg.py "$fragment"
