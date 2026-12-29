#!/usr/bin/env python3
"""Repack stock PD2339 vendor_boot.img with a built OrangeFox recovery.cpio.lz4 fragment.

Usage:
    python3 scripts/repack_vendor_boot.py \
        --stock-vendor-boot stock_vendor_boot_a.img \
        --recovery-fragment recovery.cpio.lz4 \
        --mkbootimg path/to/mkbootimg.py \
        --output PD2339-OrangeFox-vendor_boot.img \
        [--avbtool path/to/avbtool --key path/to/testkey_rsa4096.pem]
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def align(n: int, page: int = 4096) -> int:
    return (n + page - 1) // page * page


def parse_vendor_boot_v4(buf: bytes):
    if buf[:8] != b"VNDRBOOT":
        raise ValueError("Input is not a vendor_boot image (missing VNDRBOOT magic)")
    header_version = struct.unpack_from("<I", buf, 8)[0]
    if header_version != 4:
        raise ValueError(f"Expected vendor_boot header v4, got v{header_version}")
    page_size = struct.unpack_from("<I", buf, 12)[0]
    vendor_ramdisk_size = struct.unpack_from("<I", buf, 24)[0]
    cmdline = buf[28:2076].split(b"\x00", 1)[0].decode("utf-8", errors="ignore")
    dtb_size = struct.unpack_from("<I", buf, 2100)[0]
    dtb_addr = struct.unpack_from("<Q", buf, 2104)[0]
    table_size = struct.unpack_from("<I", buf, 2112)[0]
    table_entry_num = struct.unpack_from("<I", buf, 2116)[0]
    table_entry_size = struct.unpack_from("<I", buf, 2120)[0]

    ramdisk_offset = page_size
    dtb_offset = ramdisk_offset + align(vendor_ramdisk_size, page_size)
    table_offset = dtb_offset + align(dtb_size, page_size)

    platform_bytes = None
    for i in range(table_entry_num):
        p = table_offset + i * table_entry_size
        frag_size, frag_off, frag_type = struct.unpack_from("<III", buf, p)
        if frag_type == 1:  # PLATFORM
            platform_bytes = buf[ramdisk_offset + frag_off : ramdisk_offset + frag_off + frag_size]
            break

    if platform_bytes is None:
        raise ValueError("Could not find PLATFORM ramdisk fragment in stock vendor_boot")

    dtb_bytes = buf[dtb_offset : dtb_offset + dtb_size]
    return {
        "page_size": page_size,
        "cmdline": cmdline,
        "dtb_bytes": dtb_bytes,
        "dtb_addr": dtb_addr,
        "platform_bytes": platform_bytes,
        "partition_size": len(buf),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock-vendor-boot", type=Path, required=True)
    parser.add_argument("--recovery-fragment", type=Path, required=True)
    parser.add_argument("--mkbootimg", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--avbtool", type=Path)
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()

    stock = args.stock_vendor_boot.read_bytes()
    info = parse_vendor_boot_v4(stock)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp / "platform").write_bytes(info["platform_bytes"])
        (tmp / "dtb").write_bytes(info["dtb_bytes"])
        target = tmp / "vendor_boot.img"

        cmd = [
            sys.executable,
            str(args.mkbootimg.resolve()),
            "--header_version", "4",
            "--base", "0x40000000",
            "--kernel_offset", "0",
            "--pagesize", str(info["page_size"]),
            "--ramdisk_offset", "0x26f00000",
            "--tags_offset", "0x07c80000",
            "--dtb_offset", "0x07c80000",
            "--vendor_cmdline", info["cmdline"],
            "--dtb", str(tmp / "dtb"),
            "--vendor_ramdisk", str(tmp / "platform"),
            "--ramdisk_type", "RECOVERY",
            "--ramdisk_name", "recovery",
            "--vendor_ramdisk_fragment", str(args.recovery_fragment.resolve()),
            "--vendor_boot", str(target),
        ]
        subprocess.run(cmd, check=True)

        if args.avbtool and args.key:
            subprocess.run([
                str(args.avbtool.resolve()), "add_hash_footer",
                "--partition_name", "vendor_boot",
                "--image", str(target),
                "--partition_size", str(info["partition_size"]),
                "--algorithm", "SHA256_RSA4096",
                "--key", str(args.key.resolve()),
            ], check=True)
            subprocess.run([
                str(args.avbtool.resolve()), "verify_image",
                "--image", str(target),
                "--key", str(args.key.resolve()),
            ], check=True)

        result = target.read_bytes()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(result)
        digest = hashlib.sha256(result).hexdigest()
        args.output.with_suffix(args.output.suffix + ".sha256").write_text(
            f"{digest}  {args.output.name}\n"
        )
        print(f"Repacked {args.output} ({len(result)} bytes) sha256={digest}")


if __name__ == "__main__":
    main()
