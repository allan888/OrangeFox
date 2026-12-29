"""Test stock layout or package the built recovery using AOSP tools in WSL."""
from pathlib import Path
import struct
import sys
import subprocess
import tempfile

root = Path(__file__).resolve().parent
img = (root.parent/'vendor_boot.img').read_bytes()
tool = Path(sys.argv[1]).resolve()
build = len(sys.argv) == 3
fragment = Path(sys.argv[2]).resolve() if build else root.parent/'recovery-ramdisk.cpio.lz4'
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path/'platform').write_bytes(img[4096:4096+62747473])
    cmdline = img[28:2076].split(b'\0')[0].decode()
    subprocess.run([sys.executable, str(tool), '--header_version', '4',
        '--base', '0x40000000', '--kernel_offset', '0', '--pagesize', '4096',
        '--ramdisk_offset', '0x26f00000', '--tags_offset', '0x07c80000',
        '--dtb_offset', '0x07c80000', '--vendor_cmdline', cmdline,
        '--dtb', str(root/'device/vivo/PD2339/prebuilt/stock.dtb'),
        '--vendor_ramdisk', 'platform', '--ramdisk_type', 'RECOVERY',
        '--ramdisk_name', 'recovery', '--vendor_ramdisk_fragment',
        str(fragment), '--vendor_boot', 'test.bin'],
        cwd=tmp, check=True)
    if build:
        from port import verify
        target = (path/'test.bin').rename(path/'vendor_boot.img')
        avb = 'out/host/linux-x86/bin/avbtool'
        key = 'external/avb/test/data/testkey_rsa4096.pem'
        subprocess.run([avb, 'add_hash_footer', '--image', str(target),
            '--partition_name', 'vendor_boot', '--partition_size', str(len(img)),
            '--algorithm', 'SHA256_RSA4096', '--key', key], check=True)
        subprocess.run([avb, 'verify_image', '--image', str(target),
                        '--key', key], check=True)
        result = target.read_bytes()
        verify(result)
        dest = root/'out/PD2339-experimental.vendor_boot.img'
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(result)
        sys.exit(0)
    result = (path/'test.bin').read_bytes()
    end = struct.unpack_from('>Q', img, len(img)-52)[0]
    if result != img[:end]:
        diff = next((i for i,(a,b) in enumerate(zip(result,img)) if a != b), None)
        raise ValueError((len(result),end,diff))
    print(f'PASS: {end} bytes identical before AVB metadata')
