"""bundle.py NAME: the switchboard engine with chosen constants and rules compiled in -> bin/NAME/uci (source net/src/NAME)"""
import json, re, shutil, subprocess as sp, sys
from pathlib import Path
A = Path(__file__).resolve().parent; sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed"); import build
RULE = {n: i for i, n in enumerate("R1D R1S CUT CLMR TTC CCNT SOFT OPW H1 CAPF QTT TTPV SEEH NULLE QLAZY HTT PCM LMRC NOTSQ NOMT NOK1 NOCM BDEEP EVG NO7 EVQ".split())}
B = {"s_b1": (dict(malus=6, nmpg=20, qdelta=240, contb=6, qlz=560, lmpn=-1, lmrb=145, asp=9, rfpi=45, nmpx=5, futm=103, seec=87, hbm=24, corrg=16, lmrh=10, age=3), "R1D R1S CUT NOTSQ NOMT NOK1".split()),
     "s_b2": (dict(malus=5, contb=7, nmpx=7, rfp=105, hbx=1459, hbm=27, corrg=14, sef=3, semin=5, chr=0, kred=0), "R1D R1S CUT NOTSQ NOMT NOK1 PCM EVQ".split(), "s_r6n"),
     # R7's pieces pcm and hist on bundle 1; piece values are set in the source folder afterwards
     "s_b4": (dict(malus=5, nmpg=20, qdelta=240, contb=7, qlz=560, lmpn=-1, lmrb=145, asp=9, rfpi=45, nmpx=5, futm=103, seec=87, hbm=27, hbx=1459, corrg=16, lmrh=10, age=3), "R1D R1S CUT NOTSQ NOMT NOK1 PCM".split()),     # the same with today's piece values: accepted by R8
     "s_b3": (dict(malus=5, nmpg=20, qdelta=240, contb=7, qlz=560, lmpn=-1, lmrb=145, asp=9, rfpi=45, nmpx=5, futm=103, seec=87, hbm=27, hbx=1459, corrg=16, lmrh=10, age=3), "R1D R1S CUT NOTSQ NOMT NOK1 PCM".split())}
def make(name, consts, rules, base="s_c3q", out=None):
    src = A.parent / "net/src" / name; shutil.rmtree(src, ignore_errors=True); shutil.copytree(A.parent / "net/src" / base, src); p = src / "rx_params.h"; t = p.read_text()
    for k, v in consts.items(): t, n = re.subn(rf"TV\({k}, *-?\d+\)", f"TV({k}, {v})", t); assert n == 1, k
    c = src / "search.c"; u = c.read_text(); w = "int search_tune_set(const char *n, int v)\n"; assert u.count(w) == 1   # the margin tables follow the constants only through rx_apply
    if "rx_start" not in u: c.write_text(u.replace(w, "__attribute__((constructor)) static void rx_start(void) { rx_apply(); }\n" + w))
    p.write_text(t); m = sum(1 << RULE[r] for r in rules); d = A / "bin" / name; d.mkdir(exist_ok=True)
    sp.run(["gcc", "-O3", "-std=c99", "-w", *build.FLAGS, "-DR1=2", f"-DRX_INIT={m}", "engine_unity.c", "uci.c", "-o", str(d / "uci")], cwd=src, check=True)
    (d / "bundle.json").write_text(json.dumps(dict(base=base, consts=consts, rules=rules, mask=m)) + "\n"); return m
if __name__ == "__main__": print(sys.argv[1], "rule mask", make(sys.argv[1], *B[sys.argv[1]]))
