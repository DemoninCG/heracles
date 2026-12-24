#!/usr/bin/env python3
"""Freeze Heracles 3.5 final release artifacts from sealed `v35_d37r4_p22` into
`heracles/build/v35/final/` and `heracles/review/measurement/v35/final/evidence/`."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile

LAB = Path("/home/corban/heracles/heracles")
SRC_BUILD = LAB / "build/v35/mac_build/v35_d37r4_p22"
SRC_MEM = LAB / "build/v35/mac_build/v35_d37r4_p22-mem"
VERIFY_JSON = LAB / "review/measurement/v35/mac_build/v35_d37r4_p22.json"
OUT = LAB / "build/v35/final"
EVID = LAB / "review/measurement/v35/final/evidence"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import bench as v34_bench  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34"))
from v34.package import installed  # noqa: E402


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert SRC_BUILD.exists() and VERIFY_JSON.exists()
    ver = json.loads(VERIFY_JSON.read_text())
    assert ver["full"]["total_nodes"] == 20455510 and ver["full"]["total_ticks"] == 2456697
    assert ver["memdiag"]["tt_bytes"] == 1048576 and ver["memdiag"]["accel_mask"] == 3
    assert ver["memdiag"]["post_window_free"] > 122880 and ver["memdiag"]["post_window_maxblock"] > 122880

    OUT.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)

    # 1. Copy verified disk, UCI, host 1 MiB probe, and ELF symbols (for context_offset!)
    dsk = OUT / "Heracles-3.5.dsk"
    shutil.copy2(SRC_BUILD / "mac.dsk", dsk)
    shutil.copy2(SRC_BUILD / "uci", OUT / "uci")
    shutil.copy2(SRC_BUILD / "probe", OUT / "probe")
    elf_dst = OUT / "heracles/build/cmake/Heracles.code.bin.gdb"
    elf_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SRC_BUILD / "heracles/build/cmake/Heracles.code.bin.gdb", elf_dst)

    # Verify banner & host UCI
    raw_dsk = dsk.read_bytes()
    assert len(raw_dsk) == 819200
    uout = sp.check_output([str(OUT / "uci")], input="uci\nquit\n", text=True)
    assert "id name Heracles 3.5" in uout and "uciok" in uout
    pout = sp.check_output([str(OUT / "uci"), "perft"], text=True, stderr=sp.STDOUT)
    assert "11/11 passed" in pout

    # 2. Wrap into Apple Disk Copy 4.2 (.dc42)
    dc42 = OUT / "Heracles-3.5.dc42"
    make_dc42 = SRC_BUILD / "heracles/mac/make_dc42.py"
    sp.run([sys.executable, str(make_dc42), str(dsk), str(dc42)], check=True)
    assert dc42.stat().st_size == 819284

    # 3. Package standalone source tarball
    src_tgz = OUT / "Heracles-3.5-source.tar.gz"
    with tarfile.open(src_tgz, "w:gz") as tf:
        for sub in ("engine", "mac"):
            p = SRC_BUILD / "heracles" / sub
            for f in sorted(p.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    tf.add(f, arcname=f"heracles-3.5/{sub}/{f.relative_to(p)}")

    # 4. Compute context_offset (g_ctx - g_mailbox)
    syms = {}
    for line in sp.check_output(["nm", str(elf_dst)], text=True).splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[-1] in ("g_ctx", "g_mailbox"):
            syms[parts[-1]] = int(parts[0], 16)
    ctx_off = syms["g_ctx"] - syms["g_mailbox"]

    inst = installed(SRC_BUILD)
    man = v34_bench.manifest(SRC_BUILD)
    info = dict(
        version="3.5",
        name="v35_d37r4_p22",
        flags=["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"],
        disk=sha256(dsk),
        dc42=sha256(dc42),
        uci=sha256(OUT / "uci"),
        probe=sha256(OUT / "probe"),
        source_tarball=sha256(src_tgz),
        context_offset=ctx_off,
        resource_bytes=inst["resource_bytes"],
        free_hfs_bytes=man["free"],
        tt_bytes=ver["memdiag"]["tt_bytes"],
        accel_mask=ver["memdiag"]["accel_mask"],
        free_heap=ver["memdiag"]["post_window_free"],
        max_block=ver["memdiag"]["post_window_maxblock"],
        boot_ticks=ver["boot"],
        full_jit=ver["full"],
        panel_jit=ver["panel"],
        interp_specials=ver["interp"],
    )
    (EVID / "engine.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"Frozen Heracles 3.5 -> {dsk} (sha256={info['disk'][:16]}..., ctx_off={ctx_off}, rsrc={info['resource_bytes']:,} B, free_hfs={info['free_hfs_bytes']:,} B, cps={info['full_jit']['total_cps']})", flush=True)


if __name__ == "__main__":
    main()
