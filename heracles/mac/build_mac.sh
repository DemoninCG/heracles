#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SYS6_BASE="${SYS6_BASE:-/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img}"
OUT_DIR="${ROOT_DIR}/heracles/build"
AUTOLAUNCH="${AUTOLAUNCH:-1}"

mkdir -p "${OUT_DIR}/cmake"
# Each build owns its writable copy. Do not relabel the shared system
# image when building multiple variants in separate SELinux containers.
cp "${SYS6_BASE}" "${OUT_DIR}/heracles_boot_800k.dsk"

podman run --rm \
    -e "CFLAGS=${HERACLES_FLAGS:-}" -e "ASMFLAGS=${HERACLES_FLAGS:-}" \
    -v "${ROOT_DIR}:/work:Z" \
    ghcr.io/autc04/retro68 bash -c "
        set -euo pipefail
        mkdir -p /work/heracles/build/cmake
        cd /work/heracles/build/cmake
        cmake /work/heracles/mac \
            -DCMAKE_TOOLCHAIN_FILE=/Retro68-build/toolchain/m68k-apple-macos/cmake/retro68.toolchain.cmake
        make -j\$(nproc)

        cp Heracles.bin /work/heracles/build/Heracles.bin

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
