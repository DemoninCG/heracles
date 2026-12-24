"""Network evaluations per count on the main suites, by rule mask and evaluation-cache layout.  evals.py"""
import re, subprocess as sp, sys, threading
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab
A = Path(__file__).resolve().parent; SB = A.parent / "sb/heracles/engine"; S = [x for x in lab.suites() if x["key"] in lab.MAIN]
def make(name, edit=lambda e: e, flags=()):
    d = A / "bin" / ("e_" + name); d.mkdir(parents=True, exist_ok=True); sp.run(f"rm -rf {d}/engine && cp -r {SB} {d}/engine", shell=True, check=True)
    e = (d / "engine/eval.c").read_text(); a = "    if (ee->key16 == k16) {" if "    if (ee->key16 == k16) {" in e else None
    assert e.count("sc = nnue_eval_board(b);") == 1; e = e.replace("sc = nnue_eval_board(b);", "rx_ne++, sc = nnue_eval_board(b);")
    e = e.replace("EvalEntry g_eval_tt[EVAL_TT_SIZE];", 'EvalEntry g_eval_tt[EVAL_TT_SIZE];\n#include <stdio.h>\nstatic unsigned long rx_ne; __attribute__((destructor)) static void rx_out(void) { fprintf(stderr, "EVALS %lu\\n", rx_ne); }', 1)
    (d / "engine/eval.c").write_text(edit(e))
    p = d / "probe.c"; p.write_text((build.LAB / "trials/probe.c").read_text().replace("tt_init(2097152)", "tt_init(1048576)", 1))
    sp.run(["gcc", "-O2", "-std=c99", "-w", "-DRELEASE_PROBE", *build.FLAGS, "-DR1=2", *flags, "-I", str(d / "engine"), str(p), "-o", str(d / "probe")], check=True)
def run(name):
    out = {}
    def go(x): r = sp.run([str(A / "bin" / ("e_" + name) / "probe"), str(x["nodes"])], input="\n".join(x["lines"]) + "\n", capture_output=True, text=True); out[x["key"]] = (int(re.search(r"EVALS (\d+)", r.stderr)[1]), sum(int(l.split()[-1]) if False else int(l.split()[-1]) for l in []) , len(r.stdout.splitlines()))
    th = [threading.Thread(target=go, args=(x,)) for x in S]; [t.start() for t in th]; [t.join() for t in th]
    return sum(v[0] for v in out.values()) / 20455454
if __name__ == "__main__":
    big = lambda k: lambda e: e.replace("#define EVAL_TT_SIZE 131072u", f"#define EVAL_TT_SIZE {131072*k}u")
    jobs = [("off", {}, ()), ("nulle", {}, ("-DRX_INIT=8192",)), ("qlazy", {}, ("-DRX_INIT=16384",)), ("r1d", {}, ("-DRX_INIT=1",)), ("r1b", {}, ("-DRX_INIT=3",)), ("r1b+both", {}, ("-DRX_INIT=24579",)), ("ec2", big(2), ()), ("ec8", big(8), ()), ("ec64", big(64), ())]
    th = [threading.Thread(target=make, args=(n, e or (lambda x: x), f)) for n, e, f in jobs]; [t.start() for t in th]; [t.join() for t in th]
    base = None
    for n, _, _ in jobs:
        v = run(n); base = base or v; print(f"{n:9} {v:.4f} evaluations per count  ({100*(v/base-1):+.1f}%)", flush=True)
