"""PD2339 offline bring-up. Never writes a partition or modifies an input."""
import argparse
import hashlib
from pathlib import Path
import struct
from inspect_stock import img, files, align, unpack, root

tree = root / 'device/vivo/PD2339'
blobs = (
    'system/lib64/libexpat.so',
    'system/bin/vts_app_recovery', 'vendor/bin/vtsthp',
    'vendor/lib64/libvts.so', 'vendor/lib64/libvts2.so',
    'vendor/lib64/libvtsthp.so', 'vendor/lib64/libgdix_afeH018AM2900.so',
    'vendor/lib64/libgdix_tsa.so', 'vendor/lib64/libgdix_tsc.so',
    'vendor/firmware/TP-CONFIG-FW-PD2339-MODID0xE01-VER0x83.bin',
    'vendor/firmware/TP-FW-PD2339-MODID0x0E01-VER0x28006080083.bin',
    'vendor/firmware/TP-THPCFG-FW-PD2339-MODID0x0E01-VER0x07.bin',
    'vendor/firmware/touch_firmwares_recovery.bin',
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def parse(buf):
    check(len(buf) <= len(img) and len(buf) >= 4096, 'image size')
    check(buf[:24] == img[:24] and buf[28:4096] == img[28:4096], 'header changed')
    total = struct.unpack_from('<I', buf, 24)[0]
    dtb = 4096 + align(total, 4096)
    table = dtb + align(451179, 4096)
    check(table + 4096 <= len(buf), 'truncated table')
    entries = []
    end = 0
    for i in range(2):
        p = table + 108*i
        size, start = struct.unpack_from('<II', buf, p)
        check(start == end and 0 < size <= total-start, 'fragment bounds')
        end += size
        entries.append((buf[p+8:p+108], buf[4096+start:4096+end]))
    check(end == total, 'fragment total')
    return buf[dtb:table], entries


def prepare():
    dtb, entries = parse(img)
    payload = dict(files(unpack(entries[1][1])))
    dest = tree / 'prebuilt'
    dest.mkdir(exist_ok=True, parents=True)
    (dest/'stock.dtb').write_bytes(dtb[:451179])
    runtime = tree/'recovery/root/vendor/lib64/vts-runtime'
    runtime.mkdir(parents=True, exist_ok=True)
    (runtime/'libc++.so').write_bytes(payload['system/lib64/libc++.so'])
    for name in blobs:
        path = tree/'recovery/root'/name
        path.parent.mkdir(exist_ok=True, parents=True)
        check(payload[name], name)
        path.write_bytes(payload[name])
        if '/bin/' in name:
            path.chmod(0o755)
    print('Prepared DTB and', len(blobs), 'touch files')


def verify(buf):
    dtb, entries = parse(img)
    new_dtb, new = parse(buf)
    check(dtb == new_dtb, 'DTB changed')
    check(entries[0] == new[0], 'platform changed')
    check(entries[1][0] == new[1][0], 'recovery type/name/board changed')
    check(entries[1][1] != new[1][1], 'still stock recovery')
    payload = dict(files(unpack(new[1][1])))
    check(payload.get('system/bin/recovery', b'').startswith(b'\x7fELF'), 'missing recovery')
    for name in ('system/bin/init', 'system/bin/adbd', 'twres/ui.xml',
                 'twres/pages/fox.xml', 'system/etc/fox.cfg'):
        check(payload.get(name), name)
    for name in (*blobs, 'vendor/lib64/vts-runtime/libc++.so',
                 'init.recovery.mt6989.rc', 'init.recovery.touch.rc',
                 'system/etc/init/vtsthp.rc', 'system/etc/twrp.flags',
                 'system/bin/prepdecrypt.sh',
                 'vendor/etc/vintf/manifest.xml',
                 'vendor/etc/vintf/manifest/android.hardware.security.keymint-service.trustonic.xml',
                 'vendor/etc/vintf/manifest/android.hardware.gatekeeper-service.trustonic.xml',
                 'vendor/etc/vintf/manifest/android.hardware.security.secureclock-service.trustonic.xml',
                 'vendor/etc/vintf/manifest/android.hardware.security.sharedsecret-service.trustonic.xml'):
        check(payload.get(name) == (tree/'recovery/root'/name).read_bytes(), name)
    check(payload.get('system/etc/recovery.fstab') == (tree/'recovery.fstab').read_bytes(),
          'unexpected fstab')
    print('Layout OK. This check alone does not test bootability or signatures.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    check(hashlib.sha256(img).hexdigest() ==
          'fa1f9687b28a2f6a3d967ace32da0fc884f50ebd99595441fe20a47942372e46',
          'unsupported stock image')
    if args.verify:
        verify(args.verify.read_bytes())
    else:
        prepare()
