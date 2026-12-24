#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SYS6_BASE="${SYS6_BASE:-/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img}"
OUT_DIR="${ROOT_DIR}/heracles/build"
AUTOLAUNCH="${AUTOLAUNCH:-1}"
# The three flags select Heracles 3.6; without them the source builds an older engine.
HERACLES_CFLAGS="${HERACLES_CFLAGS:--DHERACLES_V33 -DC3=3 -DQ_MARGIN=31}"

mkdir -p "${OUT_DIR}/cmake"

podman run --rm \
    -e HERACLES_CFLAGS="${HERACLES_CFLAGS}" \
    -v "${ROOT_DIR}:/work:Z" \
    -v "$(dirname "${SYS6_BASE}"):/sys6:ro,Z" \
    ghcr.io/autc04/retro68 bash -c "
        set -euo pipefail
        mkdir -p /work/heracles/build/cmake
        cd /work/heracles/build/cmake
        cmake /work/heracles/mac \
            -DCMAKE_TOOLCHAIN_FILE=/Retro68-build/toolchain/m68k-apple-macos/cmake/retro68.toolchain.cmake
        make -j\$(nproc)

        PYTHONPATH=/work/heracles/mac python3 -B -c 'from pathlib import Path
import mac_rsrc
print(mac_rsrc.compress_code2_in_macbinary(Path(\"Heracles.bin\"), Path(\"/work/heracles/build/Heracles.bin\")))'
        cp /sys6/$(basename "${SYS6_BASE}") /work/heracles/build/heracles_boot_800k.dsk

        hmount /work/heracles/build/heracles_boot_800k.dsk
        hcd 'System Folder'
        hcopy -m /work/heracles/build/Heracles.bin :Heracles
        hls -la
        humount
    "

if [[ "${AUTOLAUNCH}" == "1" ]]; then
    python3 - "${OUT_DIR}/heracles_boot_800k.dsk" <<'PY'
import sys

path = sys.argv[1]
with open(path, "r+b") as f:
    bb = bytearray(f.read(1024))
    assert bb[0:2] == b'LK', f"Unexpected boot block magic: {bb[0:2]!r}"
    # HFS boot block offset 0x5A = bbHelloName (startup application, Str15)
    # Keep 0x1A (bbShellName) as 'Finder' so Cmd-Q exits cleanly back to Finder!
    name = b"Heracles"
    bb[0x5A:0x6A] = bytes([len(name)]) + name + b" " * (15 - len(name))
    f.seek(0)
    f.write(bb)
print(f"Patched boot block bbHelloName -> 'Heracles' in {path}")
PY
fi

ls -lh "${OUT_DIR}/Heracles.bin" "${OUT_DIR}/heracles_boot_800k.dsk"
