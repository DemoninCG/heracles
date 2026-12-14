#!/usr/bin/env python3
"""Convert a raw 800KB HFS floppy image (.dsk) to Apple Disk Copy 4.2 (.dc42) format."""

import struct
import sys


def dc42_checksum(data: bytes) -> int:
    s = 0
    for i in range(0, len(data), 2):
        w = (data[i] << 8) | data[i + 1]
        s = (s + w) & 0xFFFFFFFF
        s = ((s >> 1) | ((s & 1) << 31)) & 0xFFFFFFFF
    return s


def main():
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <in_800k.dsk> <out_800k.dc42>")
        sys.exit(1)
    src, dst = sys.argv[1], sys.argv[2]
    raw = open(src, "rb").read()
    assert len(raw) == 819200, f"Expected 819200 bytes (800KB), got {len(raw)}"

    name = b"Heracles 1.0"
    hdr = bytearray(84)
    hdr[0] = len(name)
    hdr[1:1 + len(name)] = name
    struct.pack_into(">IIII", hdr, 64,
                     len(raw),              # dataSize (819200)
                     0,                     # tagSize (0)
                     dc42_checksum(raw),    # dataChecksum
                     0)                     # tagChecksum
    hdr[80] = 0x01  # diskEncoding: GCR CLV 800KB double-sided
    hdr[81] = 0x22  # formatByte: Mac 800KB
    hdr[82] = 0x01  # private magic 0x0100
    hdr[83] = 0x00

    with open(dst, "wb") as f:
        f.write(hdr)
        f.write(raw)
    print(f"Wrote Disk Copy 4.2 image {dst} ({len(hdr) + len(raw):,} bytes, checksum=0x{dc42_checksum(raw):08X})")


if __name__ == "__main__":
    main()
