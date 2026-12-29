"""Inspect PD2339 vendor_boot v4 locally. Requires Python 3 and lz4."""
import hashlib
import struct
from pathlib import Path
import lz4.block

root = Path(__file__).resolve().parent
out = root / "stock"
img = (root.parent / "vendor_boot.img").read_bytes()


def u32(buf, pos):
    return struct.unpack_from("<I", buf, pos)[0]


def align(n, unit):
    return (n + unit - 1) // unit * unit


def unpack(buf):
    if buf[:4] != bytes.fromhex("02214c18"):
        raise ValueError("Expected legacy LZ4")
    pos = 4
    data = bytearray()
    while pos < len(buf):
        size = u32(buf, pos)
        pos += 4
        if size == 0 or pos + size > len(buf):
            raise ValueError("Invalid LZ4 block")
        data.extend(lz4.block.decompress(buf[pos:pos+size], uncompressed_size=8388608))
        pos += size
    return data


def files(data):
    pos = 0
    while True:
        if data[pos:pos+6] != b"070701":
            raise ValueError(f"Invalid newc at {pos}")
        size = int(data[pos+54:pos+62], 16)
        length = int(data[pos+94:pos+102], 16)
        pos += 110
        name = data[pos:pos+length-1].decode()
        if name == "TRAILER!!!":
            return
        start = align(pos + length, 4)
        pos = align(start + size, 4)
        if start + size > len(data):
            raise ValueError("Truncated CPIO")
        yield name, data[start:start+size]


if img[:8] != b"VNDRBOOT" or u32(img, 8) != 4:
    raise ValueError("Expected vendor_boot v4")
page, total, header, dtb, table, count, stride = [
    u32(img, i) for i in (12, 24, 2096, 2100, 2112, 2116, 2120)]
base = align(header, page)
offset = base + align(total, page) + align(dtb, page)
if count * stride != table or stride < 108 or offset + table > len(img):
    raise ValueError("Invalid vendor ramdisk table")
out.mkdir(exist_ok=True)
report = [f"vendor_boot sha256={hashlib.sha256(img).hexdigest()}",
          f"page={page} dtb_size={dtb} fragments={count}"]
for i in range(count):
    size, start, kind = struct.unpack_from("<III", img, offset + i * stride)
    if start + size > total:
        raise ValueError("Invalid fragment bounds")
    fragment = img[base+start:base+start+size]
    report.append(f"{i}: type={kind} offset={start} size={size} sha256={hashlib.sha256(fragment).hexdigest()}")
    ref = root.parent / "recovery-ramdisk.cpio.lz4"
    if kind == 2 and ref.exists():
        report.append(f"recovery identical={ref.read_bytes() == fragment}")
    paths = []
    for name, content in files(unpack(fragment)):
        paths.append(name)
        if name in ("init.recovery.touch.rc", "system/etc/init/vtsthp.rc",
                    "lib/modules/modules.load.recovery"):
            (out / f"{i}-{Path(name).name}").write_bytes(content)
        if name == "default.prop":
            for line in content.decode(errors="replace").splitlines():
                if line.startswith(("ro.product.device=", "ro.build.version.release=", "ro.board.platform=")):
                    report.append(line)
        if Path(name).name.startswith("fstab.") or name.endswith("/recovery.fstab"):
            target = f"{i}-{len(paths)}.fstab"
            (out / target).write_bytes(content)
            report.append(f"{name} -> {target}")
    (out / f"{i}-files.txt").write_text("\n".join(paths), encoding="utf8")
(out / "report.txt").write_text("\n".join(report), encoding="utf8")
print(*report, sep="\n")
