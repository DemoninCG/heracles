#!/usr/bin/env python3
"""Build the Mac application and boot floppy with Retro68 on Windows or Linux."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build"
RELEASE = ROOT / "releases/3.6/Heracles-3.6.dsk"
FLAGS = "-DHERACLES_V33 -DC3=3 -DQ_MARGIN=31"
IMAGE = "ghcr.io/autc04/retro68"

# Paths passed to bash are always container paths. Only the output directory
# is writable; even when using the shipped floppy we edit a temporary copy.
BUILD = """\
set -euo pipefail
cd /work/heracles/build
mkdir -p cmake
cd cmake
cmake /work/heracles/mac -DCMAKE_TOOLCHAIN_FILE=/Retro68-build/toolchain/m68k-apple-macos/cmake/retro68.toolchain.cmake
make -j$(nproc)
PYTHONPATH=/work/heracles/mac python3 -B -c 'from pathlib import Path
import mac_rsrc
print(mac_rsrc.compress_code2_in_macbinary(Path("Heracles.bin"), Path("../Heracles.bin")))'
cd ..
hmount "$FLOPPY"
hcd 'System Folder'
# Replacing an identical file would grow the HFS catalog by a sector.
# Ignore the 128-byte MacBinary header (includes the build date).
# hls can exit successfully for a missing explicit filename.
if hls -1a | grep -ix Heracles >/dev/null; then
    hcopy -m :Heracles /tmp/old.bin
fi
if ! test -f /tmp/old.bin || ! cmp -s -i 128 /tmp/old.bin Heracles.bin; then
    if test -f /tmp/old.bin; then hdel :Heracles; fi
    hcopy -m Heracles.bin :Heracles
    hcopy -m :Heracles /tmp/installed.bin
    cmp -i 128 /tmp/installed.bin Heracles.bin
fi
hls -la
humount
"""


def main():
    runtime = os.environ.get("CONTAINER_ENGINE") or ("docker" if os.name == "nt" else "podman")
    if not shutil.which(runtime):
        raise SystemExit(f"{runtime} not found. Install Docker or Podman and set CONTAINER_ENGINE.")
    base = Path(os.environ.get("SYS6_BASE") or RELEASE)
    if not base.is_file():
        raise SystemExit(f"Missing System 6 floppy: {base}. Set SYS6_BASE to an 800 KiB HFS image.")
    data = bytearray(base.read_bytes())
    if len(data) != 819200 or data[:2] != b"LK" or data[1024:1026] != b"BD":
        raise SystemExit(f"Expected a bootable, raw 800 KiB HFS floppy: {base}")
    # bbHelloName (Str15) selects the startup application. Leave bbShellName alone.
    if os.environ.get("AUTOLAUNCH", "1") == "1":
        data[0x5A:0x6A] = b"\x08Heracles".ljust(16)
    elif data[0x5A:0x63] == b"\x08Heracles":
        data[0x5A:0x6A] = data[0x1A:0x2A]
    OUT.mkdir(exist_ok=True)
    disk = OUT / "heracles_boot_800k.dsk"
    flags = os.environ.get("HERACLES_CFLAGS") or FLAGS
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        copy = Path(tmp) / "boot.dsk"
        copy.write_bytes(data)
        cmd = [runtime, "run", "--rm", "-e", f"HERACLES_CFLAGS={flags}",
               "-e", f"FLOPPY={copy.relative_to(OUT).as_posix()}"]
        for name in ("mac", "engine", "build"):
            options = "rw" if name == "build" else "ro"
            if os.name != "nt":
                options += ",Z"
            cmd.extend(["-v", f"{ROOT / name}:/work/heracles/{name}:{options}"])
        subprocess.run([*cmd, IMAGE, "bash", "-c", BUILD], check=True)
        copy.replace(disk)
    app = (OUT / "Heracles.bin").read_bytes()
    mdb = disk.read_bytes()[1024:1536]
    free = int.from_bytes(mdb[20:24], "big") * int.from_bytes(mdb[34:36], "big")
    print("Application SHA-256 (without MacBinary header):", hashlib.sha256(app[128:]).hexdigest())
    print(f"{disk} ({free:,} bytes free)")


if __name__ == "__main__":
    main()
