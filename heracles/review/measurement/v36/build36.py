#!/usr/bin/env python3
"""Heracles 3.6 sources and builds.

Every 3.6 tree starts from the frozen 3.5 source archive
(`build/v35/final/Heracles-3.5-source.tar.gz`, sha256 e657e3b3...) and applies
named edits in a fixed order:

  speed     Astra's frozen-35 speed patch (astra-speed.patch: one-checker
            evasion filter, endgame and capture n1_sync paths, quiet resume).
  mulsi3    corr_learn's 16x16 product as one MULS.W instead of __mulsi3.
  v36       version string "3.6".
  egoff     drop the HCE endgame scaling after the network (KPK and pawnless
            recognizers stay).
  head:NAME install a recalibrated readout head from heads36.py.
  tm:MASK   compile time-management changes (see tm36.md).

Usage:
  build36.py host NAME EDIT...        host uci + probe only
  build36.py mac NAME EDIT...         host uci + probe + Mac disk (+ NAME-mem MEMDIAG disk)
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile

LAB = Path("/home/corban/heracles/heracles")
HERE = Path(__file__).resolve().parent
OUT = LAB / "build/v36"
TARBALL = LAB / "build/v35/final/Heracles-3.5-source.tar.gz"
TARBALL_SHA = "e657e3b3bbbd9c88e86850b493b6bcd3ad48682892f8ad1573d091ec97898d34"
PATCH = HERE / "astra-speed.patch"
PATCH_SHA = "cec26c1a03b80d3bcc5862e84836d59985d1c0aa802855d9230a20983b71731b"
SYS6 = Path("/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img")
FLAGS = ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]


def digest(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def edit(path: Path, old: str, new: str, count: int = 1):
    s = path.read_text()
    n = s.count(old)
    assert n == count, f"{path.name}: expected {count} occurrence(s), found {n} of:\n{old[:200]}"
    path.write_text(s.replace(old, new))


def extract(root: Path) -> Path:
    assert digest(TARBALL) == TARBALL_SHA
    with tarfile.open(TARBALL) as tf:
        tf.extractall(root, filter="data")
    src = root / "heracles"
    (root / "heracles-3.5").rename(src)
    return src


# ---------------------------------------------------------------- exact edits

def e_speed(src: Path, _=None):
    assert digest(PATCH) == PATCH_SHA
    sp.run(["git", "apply", "-p1", "--whitespace=nowarn", str(PATCH)], cwd=src, check=True)


def e_mulsi3(src: Path, _=None):
    ch = src / "engine/correction.h"
    edit(ch, "static void corr_learn(", """/* 16x16 -> 32 signed product. GCC lowered the C form to a __mulsi3 call
 * inside ab_entry; MULS.W gives the identical value. */
static inline int32_t corr_mul16(int16_t a, int16_t b)
{
#ifdef __m68k__
    int32_t r = a;
    __asm__("muls.w %1,%0" : "+d"(r) : "d"(b));
    return r;
#else
    return (int32_t)a * (int32_t)b;
#endif
}

static void corr_learn(""")
    edit(ch, "int32_t scaled = (int32_t)(int16_t)diff * depth / 8;",
         "int32_t scaled = corr_mul16((int16_t)diff, depth) / 8;")


def e_v36(src: Path, _=None):
    edit(src / "engine/version.h", '#define HERACLES_VERSION "3.5"', '#define HERACLES_VERSION "3.6"')


# ---------------------------------------------------------- strength edits

EGOFF_OLD = """        /* 3. Cold-path endgame scaling (phase <= 6 only) */
        if (b->phase <= 6) {"""


def e_egoff(src: Path, _=None):
    edit(src / "engine/eval.c", EGOFF_OLD,
         """        /* 3. 3.6: no HCE endgame scaling after the network (factorial EGOFF). */
        if (0) {""")


def e_head(src: Path, name: str):
    import heads36
    heads36.install(src / "engine/nnue_data_v33.h", name)


EDITS = dict(speed=e_speed, mulsi3=e_mulsi3, v36=e_v36, egoff=e_egoff, head=e_head)


def make_source(root: Path, edits: list[str]) -> Path:
    src = extract(root)
    for e in edits:
        k, _, arg = e.partition(":")
        if k == "tm":
            import tm36
            tm36.apply(src, int(arg, 0))
        else:
            EDITS[k](src, arg or None)
    return src


# ---------------------------------------------------------------- builds

def host_build(eng: Path, dest: Path, extra: list[str] = ()):
    flags = FLAGS + list(extra)
    with (dest / "host.log").open("w") as log:
        sp.run(["gcc", "-O3", "-Wall", "-Wextra", "-std=c99", *flags, "engine_unity.c", "uci.c",
                "-o", str(dest / "uci")], cwd=eng, stdout=log, stderr=sp.STDOUT, check=True)
        probe_c = dest / "probe_1mb.c"
        probe_c.write_text((LAB / "trials/probe.c").read_text().replace("tt_init(2097152)", "tt_init(1048576)", 1))
        sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, "-I", str(eng), str(probe_c),
                "-o", str(dest / "probe")], stdout=log, stderr=sp.STDOUT, check=True)
    out = sp.check_output([str(dest / "uci"), "perft"], text=True, stderr=sp.STDOUT)
    assert "11/11 passed" in out, out


def mac_build(src: Path, dest: Path, memdiag: bool = False):
    env = dict(os.environ, HERACLES_CFLAGS=" ".join(FLAGS + (["-DMEMDIAG"] if memdiag else [])),
               SYS6_BASE=str(SYS6), AUTOLAUNCH="1")
    with (dest / "mac.log").open("w") as log:
        sp.run(["bash", str(src / "mac/build_mac.sh")], env=env, stdout=log, stderr=sp.STDOUT, check=True)
    img = src / "build/heracles_boot_800k.dsk"
    shutil.copyfile(img, dest / "mac.dsk")
    mdb = img.read_bytes()[1024:1536]
    assert mdb[:2] == b"BD"
    binary = (src / "build/Heracles.bin").read_bytes()
    return dict(free=int.from_bytes(mdb[20:24], "big") * int.from_bytes(mdb[34:36], "big"),
                resource_bytes=int.from_bytes(binary[87:91], "big"),
                application=hashlib.sha256(binary[128:]).hexdigest())


def build(name: str, edits: list[str], mac: bool) -> Path:
    dest = OUT / name
    if (dest / "manifest.json").exists():
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        tree = Path(td) / "tree"
        tree.mkdir()
        src = make_source(tree, edits)
        shutil.copytree(src, dest / "heracles")
    src = dest / "heracles"
    man = dict(name=name, edits=edits, flags=FLAGS,
               source={str(p.relative_to(dest)): digest(p) for p in sorted(src.rglob("*")) if p.is_file()})
    host_build(src / "engine", dest)
    man.update(uci=digest(dest / "uci"), probe=digest(dest / "probe"))
    if mac:
        man["mac"] = mac_build(src, dest)
        man["disk"] = digest(dest / "mac.dsk")
        mem = dest / "mem"
        mem.mkdir()
        shutil.copytree(src, mem / "heracles", ignore=shutil.ignore_patterns("build"))
        man["mem"] = mac_build(mem / "heracles", mem, memdiag=True)
    (dest / "manifest.json").write_text(json.dumps(man, indent=2) + "\n")
    print(name, "uci", man["uci"][:12], "mac", man.get("mac"), flush=True)
    return dest


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    cmd, name, *edits = sys.argv[1:]
    build(name, edits, mac=(cmd == "mac"))
