"""Host builds of the relaxed tree: hb.py NAME [flags...]  ->  bin/NAME/{uci,probe}"""
import subprocess as sp, sys
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build
A = Path(__file__).resolve().parent
TREES = {"base": A.parent / "work/heracles", "relax": A.parent / "relax/heracles", "sb": A.parent / "sb/heracles"}
def make(name, flags, tree="relax"):
    d = A / "bin" / name; d.mkdir(parents=True, exist_ok=True); src = TREES[tree]; eng = src / "engine"
    fl = [f for f in build.FLAGS if not any(x.split("=")[0] == f.split("=")[0] for x in flags)] + flags
    probe = d / "probe_1mb.c"
    probe.write_text((build.LAB / "trials/probe.c").read_text().replace("tt_init(2097152)", "tt_init(1048576)", 1))
    ps = [sp.Popen(["gcc", "-O3", "-std=c99", "-w", *fl, "engine_unity.c", "uci.c", "-o", str(d / "uci")], cwd=eng),
          sp.Popen(["gcc", "-O3", "-std=c99", "-w", "-DRELEASE_PROBE", *fl, "-I", str(eng), str(probe), "-o", str(d / "probe")]),
          sp.Popen(["gcc", "-O3", "-std=gnu99", "-w", "-DRELEASE_PROBE", "-DP6_NATIVE", *fl, "-I", str(eng), str(probe), "-o", str(d / "probe6")])]
    assert not any(p.wait() for p in ps), name
    (d / "flags.txt").write_text(tree + " " + " ".join(fl) + "\n")
if __name__ == "__main__":
    make(sys.argv[1], sys.argv[2:], "base" if sys.argv[1] == "base" else "sb" if sys.argv[1].startswith("s_") else "relax")
