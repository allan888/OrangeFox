"""Offline PD2339 vendor_boot build from the verified slot A backup."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import port

backup = Path(sys.argv[1])
lines = (backup/'SHA256SUMS').read_text().splitlines()
assert len(lines) == 18
sha = lambda x: hashlib.sha256(x).hexdigest()
for line in lines:
    digest, name = line.split()
    port.check(sha((backup/name).read_bytes()) == digest, name)
base = (backup/'vendor_boot_a.img').read_bytes()
port.check(sha(base) == 'd1a058c10b8a103402d416c30a470bd981267a8273ffd3626ce5ba731eeb3068', 'slot A')
fox = (port.root/'out/PD2339-experimental.vendor_boot.img').read_bytes()
port.verify(fox)
dtb, parts = port.parse(base)
recovery = port.parse(fox)[1][1][1]
with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    (tmp/'platform').write_bytes(parts[0][1])
    (tmp/'recovery').write_bytes(recovery)
    (tmp/'dtb').write_bytes(dtb[:451179])
    target = tmp/'vendor_boot.img'
    tool = Path('system/tools/mkbootimg/mkbootimg.py').resolve()
    subprocess.run([sys.executable,str(tool),'--header_version','4','--base','0x40000000',
        '--kernel_offset','0','--pagesize','4096','--ramdisk_offset','0x26f00000',
        '--tags_offset','0x07c80000','--dtb_offset','0x07c80000',
        '--vendor_cmdline',base[28:2076].split(b'\0')[0].decode(),'--dtb','dtb',
        '--vendor_ramdisk','platform','--ramdisk_type','RECOVERY','--ramdisk_name','recovery',
        '--vendor_ramdisk_fragment','recovery','--vendor_boot',str(target)],cwd=tmp,check=True)
    avb='out/host/linux-x86/bin/avbtool'
    key='external/avb/test/data/testkey_rsa4096.pem'
    subprocess.run([avb,'add_hash_footer','--partition_name','vendor_boot','--image',str(target),
        '--partition_size',str(len(base)),'--algorithm','SHA256_RSA4096','--key',key],check=True)
    subprocess.run([avb,'verify_image','--image',str(target),'--key',key],check=True)
    result=target.read_bytes()
    port.check(len(result)==len(base),'size')
    port.check(port.parse(result)==(dtb,[parts[0],(parts[1][0],recovery)]),'layout')
    dest=port.root/'out/PD2339-A-OrangeFox-vendor_boot.img'
    dest.write_bytes(result)
    dest.with_suffix('.img.sha256').write_text(sha(result)+'  '+dest.name+'\n')
    print('18 backups OK; platform, DTB and OrangeFox validated:',sha(result))
