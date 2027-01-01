#!/usr/bin/env python3
"""Build a boot floppy that holds Heracles and nothing else.

There is no System file and no file system. Boot blocks load and decompress
one image that contains the engine and UI at a fixed address. See README.md.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from struct import pack, unpack_from
import subprocess
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "heracles/mac")]
from link import Elf, link, relocate
from mac import command_keys, resource_fork, subset_font
from mac_rsrc import parse_rsrc_fork
from make_dc42 import dc42_checksum

RELEASE = ROOT / "heracles/releases/3.6"
BUILD = HERE / "build"
DISK_SIZE = 819200
# The ROM's system heap ends at $4E00. The decoder clears the word below IMAGE.
IMAGE = 0x4E04
RAW_REGIONS = 3
# Hashes and tables that Heracles' own tools have compressed. Coding them makes them larger.
RAW = "BOOK_DELTAS", "BOOK_ROOTS", "curve_data", "NNUE_L0_COMP"
# Characters by key code on a US keyboard
KEYS = (b"asdfhgzxcv\0bqweryt123465=97-80]ou[ip\rlj'k;\\,/nm.")
ASSEMBLE = """set -e; export PATH=$PATH:/Retro68-build/toolchain/bin
for f in boot start; do m68k-apple-macos-as -m68000 -o /floppy/build/$f.o /floppy/$f.S; done"""


def assemble():
    objects = [BUILD / "boot.o", BUILD / "start.o"]
    sources = [HERE / "boot.S", HERE / "start.S"]
    if any(not o.exists() or o.stat().st_mtime < s.stat().st_mtime for o, s in zip(objects, sources)):
        runtime = os.environ.get("CONTAINER_ENGINE") or ("docker" if os.name == "nt" else "podman")
        options = "" if os.name == "nt" else ":Z"
        subprocess.run([runtime, "run", "--rm", "--network", "none", "-v", f"{HERE}:/floppy{options}",
                        "ghcr.io/autc04/retro68", "bash", "-c", ASSEMBLE], check=True)
    return [Elf(o.read_bytes()) for o in objects]


def packer():
    program = BUILD / ("pack.exe" if os.name == "nt" else "pack")
    source = HERE / "pack.c"
    if not program.exists() or program.stat().st_mtime < source.stat().st_mtime:
        subprocess.run([os.environ.get("CC", "gcc"), "-O2", "-std=c11", "-o", program, source, "-lm"], check=True)
    return program


def read_resources(path, name):
    """Resources of a file on an HFS floppy, or of a MacBinary file."""
    data = path.read_bytes()
    if len(data) == DISK_SIZE:
        fork = resource_fork(data, name)
    else:
        data_size, size = unpack_from(">II", data, 83)
        fork = data[128 + (data_size + 127 & ~127):][:size]
    return {(kind, number): body for kind, number, _, _, body in parse_rsrc_fork(fork)[1]}


def check_same_build(elf, resources):
    """The menus come from the application and the program from the ELF."""
    for kind, number, name in ((b"CODE", 2, ".code00002"), (b"DATA", 0, ".data")):
        body = resources[kind, number]
        if body[:4] == b"HDFL":
            body = zlib.decompress(body[8:], -15)
        section = elf.section(name)
        expected = bytearray(elf.body[section])
        body = bytearray(body[len(body) - len(expected):])
        for offset, _, _, _ in elf.relocations(section):
            expected[offset:offset + 4] = body[offset:offset + 4] = bytes(4)
        if body != expected:
            raise SystemExit(f"The ELF and the application differ in {name}")


def store_targets(image, start, end):
    """Replace PC-relative displacements by the low word of the target. start.S reverses this."""
    at = start
    while at < end:
        op, = unpack_from(">H", image, at)
        at += 2
        if op & 0xF0FF == 0x6000 or op & 0xF03F == 0x403A:
            image[at:at + 2] = pack(">H", unpack_from(">H", image, at)[0] + IMAGE + at & 0xFFFF)
            at += 2


def make_tables(base, resources, system, drawn):
    """Menus, font, desktop pattern and key map, and the resource map that lists them."""
    items = sorted((kind, number, body) for (kind, number), body in resources.items() if kind in (b"MBAR", b"MENU"))
    items.append((b"PAT ", 16, system[b"PAT ", 16]))                  # desktop, for InitWindows
    items.append((b"FONT", 4 * 128 + 9, subset_font(system[b"FONT", 4 * 128 + 9], drawn)))  # Monaco 9
    kinds = list(dict.fromkeys(kind for kind, _, _ in items))
    types_at, references_at = 28, 28 + 2 + 8 * len(kinds)
    bodies = base + references_at + 12 * len(items)

    # Header and next map are filled in at startup. This is file 2.
    out = bytearray(pack(">20xHHHH", 2, 0, types_at, references_at + 12 * len(items)))
    out += pack(">H", len(kinds) - 1)
    at = references_at - types_at
    for kind in kinds:
        count = sum(k == kind for k, _, _ in items)
        out += pack(">4sHH", kind, count - 1, at)
        at += 12 * count
    data = bytearray()
    for _, number, body in items:
        data += bytes(len(data) & 1)
        out += pack(">hhII", number, -1, len(body), bodies + len(data))
        data += body
    # Heracles only uses the keyboard with Command. That includes Command-period.
    wanted = set(b".").union(*(command_keys(body) for kind, _, body in items if kind == b"MENU"))
    data += bytes(c if c in wanted or c - 32 in wanted else 0 for c in KEYS)
    symbols = {"RESOURCE_MAP": base, "REFERENCES": base + references_at, "REFERENCE_COUNT": len(items),
               "KEYS": base + len(out) + len(data) - len(KEYS), "KEY_COUNT": len(KEYS)}
    out += data
    out += bytes(-len(out) & 3)
    symbols["MAP_HANDLE"] = base + len(out)
    out += pack(">I", base)
    return bytes(out), symbols


def build(elf_path, app_path, system_path):
    BUILD.mkdir(exist_ok=True)
    boot, start = assemble()
    pack_program = packer()
    elf_bytes = elf_path.read_bytes()
    application, system = read_resources(app_path, b"Heracles"), read_resources(system_path, b"System")
    elf = Elf(elf_bytes)
    check_same_build(elf, application)

    start_code = start.body[start.section(".text")]
    image, bss, lookup, report = link(elf_bytes, IMAGE, len(start_code))
    code_end = lookup("_edata") - report["data"] - IMAGE

    # Leave holes for the tables that are stored as they are.
    raw, holes = b"", []
    for at, size in sorted((s[1] + lookup(s[0]) - s[1] - IMAGE, s[2]) for s in elf.symbols if s[0] in RAW):
        raw += image[at:at + size]
        if holes and sum(holes[-1]) == at:
            holes[-1][1] += size
        else:
            holes.append([at, size])
    if len(holes) != RAW_REGIONS:
        raise SystemExit(f"start.S expects {RAW_REGIONS} separate raw tables, found {len(holes)}")

    # Everything the UI prints in Monaco, plus what it builds from numbers and moves
    drawn = set(b"0123456789+-abcdefghnqr")
    for at in report["texts"]:
        drawn.update(image[at:image.index(0, at)])

    # The menus and other tables take the start of BSS, so BSS moves up behind them.
    tables, more = make_tables(IMAGE + len(image), application, system, drawn)
    image, bss, lookup, _ = link(elf_bytes, IMAGE, len(start_code), len(tables))
    for at, size in holes:
        image[at:at + size] = bytes(size)
    image[len(image) - len(tables):] = tables
    symbols = more | {"IMAGE": IMAGE, "MAIN": lookup("main"), "CODE_END": IMAGE + code_end}
    for i, (at, size) in enumerate(holes):
        symbols |= {f"RAW{i}": IMAGE + at, f"RAW{i}_SIZE": size}
    heap = IMAGE + len(image) + bss
    symbols |= {"IMAGE_END": IMAGE + len(image), "HEAP": heap + (-heap & 3)}
    image[:len(start_code)] = relocate(start, IMAGE, symbols)

    (BUILD / "image.bin").write_bytes(image)        # what memory will hold, for check.py
    packed = bytearray(image)
    store_targets(packed, len(start_code), code_end)
    (BUILD / "image.pack").write_bytes(packed)
    subprocess.run([pack_program, BUILD / "image.pack", BUILD / "image.lz",
                    f"{code_end}:255", f"{len(image)}:0"], check=True, stdout=subprocess.DEVNULL)
    stream = (BUILD / "image.lz").read_bytes()
    used = len(boot.body[boot.section(".text")]) + len(stream) + len(raw)
    blocks = (used + 511) // 512
    symbols["DISK_BYTES"] = blocks * 512
    if used > DISK_SIZE:
        raise SystemExit(f"{used - DISK_SIZE:,} bytes too many for the disk")
    # The boot stack is just below the data at $200000.
    if symbols["IMAGE_END"] > 0x1F0000:
        raise SystemExit("The image has outgrown the memory layout in boot.S")
    content = relocate(boot, 0, symbols) + stream + raw
    assert len(content) == used
    return content + bytes(DISK_SIZE - used), {
        "elf_sha256": hashlib.sha256(elf_bytes).hexdigest(),
        "used_bytes": used, "used_blocks": blocks, "free_bytes": DISK_SIZE - blocks * 512,
        "loader": used - len(stream) - len(raw), "compressed": len(stream), "raw": len(raw),
        "image_bytes": len(image), "image_sha256": hashlib.sha256(image).hexdigest(),
        "bss_bytes": bss, "heap_start": symbols["HEAP"], "relocations": report["relocations"],
        "unused": report["unused"],
        "raw_tables": [[IMAGE + at, size] for at, size in holes],
        "symbols": {name: symbols[name] for name in ("IMAGE", "CODE_END", "IMAGE_END", "RESOURCE_MAP", "MAIN")}}


def disk_copy(disk, name):
    """Apple Disk Copy 4.2 image, for writing a real floppy."""
    return (pack(">64pIIIIBBH", name, len(disk), 0, dc42_checksum(disk), 0, 1, 0x22, 0x100) + disk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, default=RELEASE / "Heracles-3.6.elf",
                        help="program with relocations (heracles/build/cmake/Heracles.code.bin.gdb after make mac)")
    parser.add_argument("--app", type=Path, default=RELEASE / "Heracles-3.6.dsk",
                        help="the same build as a MacBinary file (heracles/build/Heracles.bin) or on an ordinary floppy")
    parser.add_argument("--system", type=Path, default=RELEASE / "Heracles-3.6.dsk",
                        help="System 6 floppy, for the Monaco 9 font and the desktop pattern")
    parser.add_argument("-o", "--output", type=Path, default=HERE / "Heracles-3.6-minimal.dsk",
                        help="raw image. A .dc42 and a .json report go next to it.")
    args = parser.parse_args()
    if not shutil.which(os.environ.get("CC", "gcc")):
        raise SystemExit("GCC not found")
    disk, report = build(args.elf, args.app, args.system)
    args.output.write_bytes(disk)
    args.output.with_suffix(".dc42").write_bytes(disk_copy(disk, args.output.stem.encode()[:63]))
    report["disk_sha256"] = hashlib.sha256(disk).hexdigest()
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"{args.output}: {report['used_bytes']:,} bytes used "
          f"(loader {report['loader']}, compressed {report['compressed']:,}, raw tables {report['raw']:,}), "
          f"{report['free_bytes']:,} bytes free")


if __name__ == "__main__":
    main()
