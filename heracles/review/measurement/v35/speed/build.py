"""Build the exact-speed working tree: Mac disk, and optionally host tools and a memory-diagnostic disk.

  build.py NAME [--host] [--mem] [--flags "-DX ..."] [--bench main|special|all]

Uses $FAST_TREE, build/fast35/work if present, or this checkout. Outputs go to build/fast35/out/NAME.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[3]
OUT = LAB / "build/fast35"
TREE = Path(os.environ.get("FAST_TREE", OUT / "work" if (OUT / "work").is_dir() else LAB.parent)).resolve()
FLAGS = ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]
SYS6 = Path(os.environ.get("SYS6_BASE", "/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img"))
if "SYS6_BASE" not in os.environ and not SYS6.is_file():
    SYS6 = LAB / "releases/3.6/Heracles-3.6.dsk"


def mac(src, dest, extra):
    env = dict(os.environ, HERACLES_CFLAGS=" ".join(FLAGS + extra), SYS6_BASE=str(SYS6), AUTOLAUNCH="1")
    log = dest / "mac.log"
    with log.open("w") as f:
        driver = src / "mac/build_mac.py"
        cmd = [sys.executable, str(driver)] if driver.is_file() else ["bash", str(src / "mac/build_mac.sh")]
        r = sp.run(cmd, env=env, stdout=f, stderr=sp.STDOUT)
    if r.returncode:
        text = log.read_text(errors="replace").splitlines()
        bad = [x for x in text if "rror" in x or "undefined" in x]
        print("\n".join((bad or text)[-40:]))
        raise SystemExit("mac build failed: " + str(log))
    img = src / "build/heracles_boot_800k.dsk"
    shutil.copyfile(img, dest / "mac.dsk")
    shutil.copyfile(src / "build/cmake/Heracles.code.bin.gdb", dest / "mac.elf")
    mdb = img.read_bytes()[1024:1536]
    assert mdb[:2] == b"BD"
    app = (src / "build/Heracles.bin").read_bytes()
    return dict(free=int.from_bytes(mdb[20:24], "big") * int.from_bytes(mdb[34:36], "big"),
                application=hashlib.sha256(app[128:]).hexdigest())


def host(src, dest, extra):
    flags = FLAGS + extra
    eng = src / "engine"
    sp.run(["gcc", "-O3", "-Wall", "-Wextra", "-std=c99", *flags, "engine_unity.c", "uci.c", "-o", str(dest / "uci")],
           cwd=eng, check=True)
    # Keep a standalone copy for the tracing tools that instrument it later.
    probe = dest / "probe_1mb.c"
    probe.write_text("#define PROBE_1MB\n" + (LAB / "trials/probe.c").read_text())
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, "-I", str(eng), str(probe), "-o", str(dest / "probe")],
           check=True)
    assert "11/11 passed" in sp.check_output([str(dest / "uci"), "perft"], text=True, stderr=sp.STDOUT)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--host", action="store_true")
    ap.add_argument("--mem", action="store_true")
    ap.add_argument("--flags", default="")
    ap.add_argument("--bench")
    ap.add_argument("-j", type=int, default=10)
    a = ap.parse_args()
    dest = OUT / "out" / a.name
    dest.mkdir(parents=True, exist_ok=True)
    extra = a.flags.split()
    t = time.time()
    man = dict(name=a.name, flags=FLAGS + extra)
    if a.host:
        host(TREE / "heracles", dest, extra)
    man["mac"] = mac(TREE / "heracles", dest, extra)
    if a.mem:
        mem = dest / "mem"
        shutil.rmtree(mem, ignore_errors=True)
        mem.mkdir()
        for folder in ("engine", "mac"):
            shutil.copytree(TREE / "heracles" / folder, mem / "heracles" / folder)
        man["mem"] = mac(mem / "heracles", mem, extra + ["-DMEMDIAG"])
    (dest / "manifest.json").write_text(json.dumps(man, indent=2) + "\n")
    print(a.name, "free", man["mac"]["free"], man["mac"]["application"][:12], f"{time.time() - t:.0f}s", flush=True)
    if a.bench:
        raise SystemExit(sp.run([sys.executable, "-B", str(HERE / "lab.py"), "bench", str(dest / "mac.dsk"),
                                 "--suite", a.bench, "-j", str(a.j), "--json", str(dest / f"bench-{a.bench}.json")]).returncode)
