#!/usr/bin/env python3
"""Interleave the Macintosh Plus v3 chips from a local MAME macplus.zip."""
import argparse
from pathlib import Path
import struct
from zipfile import BadZipFile, ZipFile


CHIPS = (("342-0341-c.u6d", 0xF69697E6), ("342-0342-b.u8d", 0x49F25913))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", default=Path("macplus.zip"))
    parser.add_argument("output", type=Path, nargs="?", default=Path("vMac.ROM"))
    args = parser.parse_args()
    rom = bytearray(128 * 1024)
    try:
        with ZipFile(args.archive) as archive:
            for offset, (name, crc) in enumerate(CHIPS):
                chip = archive.getinfo(name)
                if chip.file_size != 65536 or chip.CRC != crc:
                    parser.error(f"Expected a 64 KiB {name} with CRC32 {crc:08X}")
                # ZipFile.read also checks the data against the stored CRC.
                rom[offset::2] = archive.read(chip)
        checksum = sum(struct.unpack_from(">65534H", rom, 4))
        if checksum != 0x4D1F8172 or checksum != int.from_bytes(rom[:4], "big"):
            parser.error("Macintosh Plus v3 ROM checksum mismatch")
        if args.output.exists():
            if args.output.read_bytes() != rom:
                parser.error(f"Refusing to overwrite a different file: {args.output}")
        else:
            with args.output.open("xb") as f:
                f.write(rom)
    except (OSError, KeyError, BadZipFile) as exc:
        parser.error(str(exc))
    print(f"{args.output}: Macintosh Plus v3, {len(rom):,} bytes, checksum {checksum:08X}")


if __name__ == "__main__":
    main()
