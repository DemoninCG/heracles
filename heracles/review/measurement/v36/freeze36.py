#!/usr/bin/env python3
"""Freeze a verified 3.6 build (build/v36/NAME) as Heracles 3.6:
build/v36/final/{Heracles-3.6.dsk,.dc42,uci,probe,ELF,source tarball} and
review/measurement/v36/final/evidence/engine.json.

  python -B freeze36.py NAME
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile

LAB = Path("/home/corban/heracles/heracles")
HERE = Path(__file__).resolve().parent
OUT = LAB / "build/v36/final"
EVID = HERE / "final/evidence"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main(name):
    src = LAB / "build/v36" / name
    man = json.loads((src / "manifest.json").read_text())
    ver = json.loads((HERE / "evidence" / f"verify-{name}.json").read_text())["mac"]
    assert "v36" in man["edits"]
    mem = ver["memdiag"]
    assert mem["tt_bytes"] == 1048576 and mem["accel_mask"] == 3
    assert mem["post_window_free"] > 122880 and mem["post_window_maxblock"] > 122880
    assert all(t <= 2400 for t in ver["boot"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)
    dsk = OUT / "Heracles-3.6.dsk"
    shutil.copy2(src / "mac.dsk", dsk)
    for f in ("uci", "probe"):
        shutil.copy2(src / f, OUT / f)
    elf = OUT / "heracles/build/cmake/Heracles.code.bin.gdb"
    elf.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "heracles/build/cmake/Heracles.code.bin.gdb", elf)
    out = sp.check_output([str(OUT / "uci")], input="uci\nquit\n", text=True)
    assert "id name Heracles 3.6" in out, out
    assert "11/11 passed" in sp.check_output([str(OUT / "uci"), "perft"], text=True, stderr=sp.STDOUT)
    dc42 = OUT / "Heracles-3.6.dc42"
    sp.run([sys.executable, str(src / "heracles/mac/make_dc42.py"), str(dsk), str(dc42)], check=True)
    tgz = OUT / "Heracles-3.6-source.tar.gz"
    with tarfile.open(tgz, "w:gz") as tf:
        for sub in ("engine", "mac"):
            root = src / "heracles" / sub
            for f in sorted(root.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    tf.add(f, arcname=f"heracles-3.6/{sub}/{f.relative_to(root)}")
    syms = {}
    for line in sp.check_output(["nm", str(elf)], text=True).splitlines():
        p = line.split()
        if len(p) == 3 and p[-1] in ("g_ctx", "g_mailbox"):
            syms[p[-1]] = int(p[0], 16)
    info = dict(version="3.6", name=name, edits=man["edits"], flags=man["flags"],
                disk=sha(dsk), dc42=sha(dc42), uci=sha(OUT / "uci"), probe=sha(OUT / "probe"),
                source_tarball=sha(tgz), context_offset=syms["g_ctx"] - syms["g_mailbox"],
                resource_bytes=man["mac"]["resource_bytes"], free_hfs_bytes=man["mac"]["free"],
                application=man["mac"]["application"], tt_bytes=mem["tt_bytes"],
                accel_mask=mem["accel_mask"], free_heap=mem["post_window_free"],
                max_block=mem["post_window_maxblock"], boot_ticks=ver["boot"],
                full_jit=ver["jit_full"], interp_specials=ver["interp_specials"])
    (EVID / "engine.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps({k: info[k] for k in ("disk", "uci", "probe", "context_offset", "free_hfs_bytes")}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
