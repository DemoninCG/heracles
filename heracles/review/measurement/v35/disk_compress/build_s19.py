#!/usr/bin/env python3
"""Heracles 3.5 §19 Prototype:
  1. Dead newlib stdio / atexit / exit / malloc / libInterface glue pruning (~8.5 KB)
  2. Built-in Retro68 --mac-strip-macsbug (~2 KB) + clean 2-segment map (drops CODE 3..8, ~0.6 KB)
  3. Boot-time RFC-1951 raw DEFLATE decompression of 'CODE' id=2 via
     -Wl,--wrap=RETRO68LOADSEGMENT (~18.5 KB net!)

Supports building on top of:
  - s19_base      : locked 3.4 + §19
  - s19_v2        : Pilot 1 smc_v2 + §19
  - s19_v2-mem    : Pilot 1 smc_v2 + §19 + MEMDIAG
  - s19_v2_l1l2   : Pilot 1 smc_v2 + L1 + L2 (joint-compact) + §19
  - s19_v2_l1l2-mem
"""
import argparse
import os
import shutil
import struct
import subprocess as sp
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s19"

sys.path.insert(0, str(LAB / "review/measurement/v35/smc_pilot"))
import build_pilot as bp  # noqa: E402
import build_v2 as bv2  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(HERE))
import mac_rsrc  # noqa: E402

SEGS_TXT = ""


def apply_s19(src: Path):
    """Add §19 boot-time CODE 2 raw DEFLATE + dead stdio/malloc pruning to `src`."""
    shutil.copy(HERE / "crt_inflate.c", src / "mac/crt_inflate.c")
    shutil.copy(HERE / "crt_wrap.S", src / "mac/crt_wrap.S")
    (src / "mac/segs.txt").write_text(SEGS_TXT)

    # Wrap host-only malloc/free in tt.c under #ifndef __m68k__ so Mac doesn't pull in malloc.c.obj!
    tt = src / "engine/tt.c"
    bp.edit(tt,
            "    if (g_owned && g_tt) {\n        free(g_tt);\n    }\n    g_owned = 0;",
            "#ifndef __m68k__\n    if (g_owned && g_tt) {\n        free(g_tt);\n    }\n#endif\n    g_owned = 0;")
    bp.edit(tt,
            "int tt_init(uint32_t bytes)\n{",
            "#ifndef __m68k__\nint tt_init(uint32_t bytes)\n{")
    bp.edit(tt,
            "    g_mask = 0;\n    g_owned = 0;\n}",
            "    g_mask = 0;\n    g_owned = 0;\n}\n#endif")

    # Build crt_inflate.c + crt_wrap.S as s19/libretrocrt.a so Elf2Mac's
    # `*/libretrocrt.a:*(.text*)` rule places them directly inside CODE 1!
    cm = src / "mac/CMakeLists.txt"
    bp.edit(cm,
            "    m68k_hot.S\n    heracles.r\n)",
            "    m68k_hot.S\n    heracles.r\n)\n"
            "add_library(s19crt STATIC crt_inflate.c crt_wrap.S)\n"
            "set_target_properties(s19crt PROPERTIES OUTPUT_NAME retrocrt ARCHIVE_OUTPUT_DIRECTORY \"${CMAKE_CURRENT_BINARY_DIR}/s19\")\n"
            "target_compile_options(s19crt PRIVATE -Os)\n"
            "target_link_libraries(Heracles PRIVATE \"-Wl,--whole-archive\" s19crt \"-Wl,--no-whole-archive\")\n"
            "target_link_options(Heracles PRIVATE\n"
            "    \"LINKER:--mac-strip-macsbug\"\n"
            "    \"LINKER:--mac-segments\"\n"
            "    \"LINKER:${CMAKE_CURRENT_SOURCE_DIR}/segs.txt\"\n"
            "    \"LINKER:--wrap=RETRO68LOADSEGMENT\"\n"
            ")")


def compile_arm_s19(src_heracles: Path, destination: Path, host_flags, mac_flags):
    """Build Heracles Mac binary, raw-DEFLATE compress CODE 2 in Heracles.bin, install on 800 KiB floppy."""
    work_root = destination
    work_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src_heracles, work_root / "heracles")
    cflags = " ".join(mac_flags)

    # Step 1: Compile & link via Retro68 (producing uncompressed Heracles.bin + ELF)
    cmd1 = [
        "podman", "run", "--rm", "--pull=never", "--network=none", "--cpus=1",
        "-e", f"HERACLES_CFLAGS={cflags}",
        "-v", f"{work_root}:/work:Z",
        "ghcr.io/autc04/retro68", "bash", "-c",
        """set -euo pipefail
mkdir -p /work/heracles/build/cmake
cd /work/heracles/build/cmake
cmake /work/heracles/mac -DCMAKE_TOOLCHAIN_FILE=/Retro68-build/toolchain/m68k-apple-macos/cmake/retro68.toolchain.cmake
make -j1
cp Heracles.bin /work/heracles/build/Heracles_uncomp.bin
m68k-apple-macos-size -A Heracles.code.bin.gdb
"""
    ]
    res1 = sp.run(cmd1, text=True, capture_output=True)
    (work_root / "build1.log").write_text(res1.stdout + "\n" + res1.stderr)
    if res1.returncode != 0:
        print(res1.stdout[-2500:])
        print(res1.stderr[-2500:])
        raise RuntimeError(f"Retro68 compile failed for {destination.name}")

    # Step 2: Compress 'CODE' id=2 in Heracles_uncomp.bin -> Heracles.bin
    uncomp = work_root / "heracles/build/Heracles_uncomp.bin"
    comp = work_root / "heracles/build/Heracles.bin"
    old_rlen, new_rlen, stats = mac_rsrc.compress_code2_in_macbinary(uncomp, comp, seg_ids=(2,))

    # Step 3: Copy compressed Heracles.bin onto pinned System 6.0.8 800 KiB floppy
    cmd2 = [
        "podman", "run", "--rm", "--pull=never", "--network=none", "--cpus=1",
        "-v", f"{work_root}:/work:Z",
        "-v", f"{bp.SYS6_BASE.parent}:/sys6:ro,Z",
        "ghcr.io/autc04/retro68", "bash", "-c",
        f"""set -euo pipefail
cp /sys6/{bp.SYS6_BASE.name} /work/heracles/build/heracles_boot_800k.dsk
hmount /work/heracles/build/heracles_boot_800k.dsk
hcd 'System Folder'
hcopy -m /work/heracles/build/Heracles.bin :Heracles
hls -la
humount
"""
    ]
    res2 = sp.run(cmd2, text=True, capture_output=True)
    (work_root / "build2.log").write_text(res2.stdout + "\n" + res2.stderr)
    if res2.returncode != 0:
        print(res2.stdout[-2500:])
        print(res2.stderr[-2500:])
        raise RuntimeError(f"HFS copy failed for {destination.name}")

    # Patch HFS boot block bbHelloName -> 'Heracles'
    dsk = work_root / "heracles/build/heracles_boot_800k.dsk"
    bb = bytearray(dsk.read_bytes())
    assert bb[0:2] == b"LK"
    name = b"Heracles"
    bb[0x5A:0x6A] = bytes([len(name)]) + name + b" " * (15 - len(name))
    (work_root / "mac.dsk").write_bytes(bb)
    dsk.write_bytes(bb)

    # Build host probe (exact parity reference)
    sp.run(["nice", "-n", "19", "gcc", "-std=c99", "-O3", "-DRELEASE_PROBE",
            *host_flags, "-I", str(work_root / "heracles/engine"),
            str(bp.TRIALS_PROBE), "-o", str(work_root / "probe")], check=True)

    return old_rlen, new_rlen, stats, res1.stdout


def print_rsrc_breakdown(bin_path: Path):
    mb = bin_path.read_bytes()
    rlen = struct.unpack(">I", mb[87:91])[0]
    _, items = mac_rsrc.parse_rsrc_fork(mb[128 : 128 + rlen])
    for rtype, rid, _, _, payload in items:
        if len(payload) >= 100 or rtype == b"CODE":
            print(f"    {rtype.decode('latin1'):4s} id={rid:3d}: {len(payload):7,d} B")


def build_arm(arm: str, force: bool = True):
    OUT.mkdir(parents=True, exist_ok=True)
    folder = OUT / arm
    if force and folder.exists():
        shutil.rmtree(folder)

    mac_flags = list(bp.BASE_FLAGS)
    host_flags = list(bp.BASE_FLAGS)
    is_v2 = "v2" in arm
    if is_v2:
        mac_flags.append("-DSMC_ROOT")
    if arm.endswith("-mem"):
        mac_flags.append("-DMEMDIAG")

    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        if is_v2:
            bv2.apply_v2(src)
            # Inside compressed CODE 2, -O2 on jit68k.c cuts cold boot by ~80 ticks for ~200 B!
            bp.edit(src / "mac/CMakeLists.txt",
                    'set_source_files_properties(jit68k.c PROPERTIES COMPILE_FLAGS "-Os")',
                    'set_source_files_properties(jit68k.c PROPERTIES COMPILE_FLAGS "-O2")')
        apply_s19(src)
        old_rlen, new_rlen, stats, log1 = compile_arm_s19(src, folder, host_flags, mac_flags)

    free_b = bp.hfs_free_bytes(folder / "mac.dsk")
    print(f"\n=== Built {arm} ===")
    print(f"  Uncompressed rsrc : {old_rlen:,} B (locked 3.4 = 156,507 B -> prune+strip delta {old_rlen - 156507:+d} B)")
    print(f"  Compressed rsrc   : {new_rlen:,} B (vs locked 3.4: {new_rlen - 156507:+d} B!!)")
    for rid, (raw_sz, comp_sz) in stats.items():
        print(f"  CODE {rid} DEFLATE   : {raw_sz:,} B -> {comp_sz:,} B (saved {raw_sz - comp_sz:,} B)")
    print(f"  Free HFS space    : {free_b:,} B ({free_b // 512} blocks = {free_b / 1024:.2f} KiB FREE!!)")
    print("  Resources:")
    print_rsrc_breakdown(folder / "heracles/build/Heracles.bin")
    return folder


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("arms", nargs="*", default=["s19_base", "s19_v2", "s19_v2-mem"])
    args = ap.parse_args()
    for a in args.arms:
        build_arm(a, force=True)
