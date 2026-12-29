"""Build an offline, RAM-only PD2339 test image. No USB commands."""
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
import lz4.block
from port import root, parse, files, unpack, align, check

out = root / 'out'
def read(name, digest):
    b = (root / name).read_bytes()
    check(hashlib.sha256(b).hexdigest() == digest, name)
    return b

boot = read('stock/live-boot_a.img', '50c03fc589cb1734da60c69a121352c151215302386babd458752d4a10c2be50')
vendor = read('stock/live-vendor_boot_a.img', 'd1a058c10b8a103402d416c30a470bd981267a8273ffd3626ce5ba731eeb3068')
fox = read('out/PD2339-experimental.vendor_boot.img', 'e19aecd49810da5db5d40fe8bc9feba840c44ab687a0d4556f14d6be4bdddc94')
init = read('out/pd2339-first-stage-init', '7cdbfd0738735b662e86acd375d617d5a7eb54eaae0f07a16fc337ae4cb07902')
size, rd, osver = struct.unpack_from('<III', boot, 8)
check(boot[:8] == b'ANDROID!' and rd == 0 and boot[40] == 4, 'unexpected boot')
kernel = boot[4096:4096+size]
platform = unpack(parse(vendor)[1][0][1])
recovery = unpack(parse(fox)[1][1][1])
archive = bytearray()

def append(header, name, data):
    name = name.encode()+b'\0'
    header[54:62] = b'%08x' % len(data)
    header[94:102] = b'%08x' % len(name)
    archive.extend(header + name)
    archive.extend(bytes(-len(archive)%4))
    archive.extend(data)
    archive.extend(bytes(-len(archive)%4))

def entries(buf):
    pos = 0
    for name, data in files(buf):
        yield name, buf[pos:pos+110], data
        pos = align(align(pos+111+len(name.encode()),4)+len(data),4)

for n,h,d in entries(platform):
    if n in ('lib','lib/modules') or n.startswith('lib/modules/'):
        append(h,n,d)

guard = b'''#!/system/bin/sh
while read -r src dest kind opts rest; do
    if [ "$dest" = /dev/block ] && [ "$kind" = tmpfs ]; then
        case ",$opts," in
            *,ro,*) exec /system/bin/recovery ;;
        esac
    fi
done < /proc/mounts
echo "PD2339: block isolation failed" > /dev/kmsg
exit 1
'''
for n,h,d in entries(recovery):
    if n == 'init':
        h[14:22] = b'%08x' % 0o100755
        d = init
    if n == 'system/etc/init/hw/init.rc':
        check(d.count(b'    class_start default') == 1, 'init hook')
        d = d.replace(b'    class_start default', b'    mkdir /dev/block 0755 root root\n    mount tmpfs tmpfs /dev/block ro nodev nosuid noexec\n    class_start default')
    if n == 'init.recovery.service.rc':
        check(d.count(b'service recovery /system/bin/recovery') == 1, 'service hook')
        d = d.replace(b'service recovery /system/bin/recovery', b'service recovery /system/bin/sh /pd2339-guard.sh')
        g = h[:]
        g[6:14] = b'000f1111'
        append(g,'pd2339-guard.sh',guard)
    append(h,n,d)
append(bytearray(b'070701'+b'0'*104),'TRAILER!!!',b'')
archive.extend(bytes(-len(archive)%512))
ramdisk = bytearray.fromhex('02214c18')
for pos in range(0,len(archive),8388608):
    block = lz4.block.compress(archive[pos:pos+8388608], store_size=False)
    ramdisk.extend(struct.pack('<I',len(block))+block)

with tempfile.TemporaryDirectory() as temp:
    t = Path(temp)
    (t/'kernel').write_bytes(kernel)
    (t/'rd').write_bytes(ramdisk)
    subprocess.run([sys.executable,str(Path(sys.argv[1]).resolve()),'--header_version','4',
        '--kernel','kernel','--ramdisk','rd','--cmdline','twrpfastboot=1',
        '--os_version', '.'.join(str((osver>>s)&127) for s in (25,18,11)),
        '--os_patch_level',f'{2000+((osver>>4)&127)}-{osver&15:02d}-01',
        '-o','test.img'],cwd=t,check=True)
    result = (t/'test.img').read_bytes()
check(result[:12]==boot[:12] and result[16:44]==boot[16:44], 'header')
check(result[4096:4096+size]==kernel and len(result)<134217728,'kernel or size')
start=4096+align(size,4096)
payload=dict(files(unpack(result[start:start+struct.unpack_from('<I',result,12)[0]])))
check(payload['init']==init and payload['pd2339-guard.sh']==guard and
      b'ro nodev' in payload['system/etc/init/hw/init.rc'] and
      b'/pd2339-guard.sh' in payload['init.recovery.service.rc'], 'guard')
check('twres/pages/fox.xml' in payload and 'lib/modules/vivo_ts.ko' in payload and
      'lib/modules/vr.ko' not in payload and b'/misc' not in payload['system/etc/recovery.fstab'], 'payload')
target=out/'PD2339-RAM-ONLY-boot.img'
target.write_bytes(result)
print(target,len(result),hashlib.sha256(result).hexdigest())
