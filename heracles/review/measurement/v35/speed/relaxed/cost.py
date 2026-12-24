"""Host counters per count for time prices: network evaluations, quiet and capture generations, over the 248 main searches. cost.py SRC:MASK ..."""
import re, shutil, subprocess as sp, sys, threading
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed"); import build, lab, json, os
A = Path(__file__).resolve().parent; S = [x for x in lab.suites() if x["key"] in lab.MAIN]
def make(tag, src, mask):
    d = A / "bin" / ("c_" + tag); shutil.rmtree(d, ignore_errors=True); shutil.copytree(A.parent / "net/src" / src, d / "engine")
    p = d / "engine/eval.c"; t = p.read_text(); assert t.count("sc = nnue_eval_board(b);") == 1
    t = t.replace("sc = nnue_eval_board(b);", "rx_ne++, sc = nnue_eval_board(b);").replace("EvalEntry g_eval_tt[EVAL_TT_SIZE];", 'EvalEntry g_eval_tt[EVAL_TT_SIZE];\n#include <stdio.h>\nunsigned long rx_ne, rx_nq, rx_nt; __attribute__((destructor)) static void rx_out(void) { fprintf(stderr, "EVALS %lu %lu %lu\\n", rx_ne, rx_nq, rx_nt); }', 1); p.write_text(t)
    g = d / "engine/movegen.c"; t = g.read_text(); n = 0
    for f, c in (("movegen_quiet", "rx_nq"), ("movegen_tactical", "rx_nt")):
        t, k = re.subn(rf"(\nint {f}\([^;{{]*\)\s*\{{)", rf"\1 {{ extern unsigned long {c}; {c}++; }}", t); n += k
    g.write_text(t); q = d / "probe.c"; q.write_text((build.LAB / "trials/probe.c").read_text().replace("tt_init(2097152)", "tt_init(1048576)", 1))
    sp.run(["gcc", "-O2", "-std=c99", "-w", "-DRELEASE_PROBE", *build.FLAGS, "-DR1=2", f"-DRX_INIT={mask}", "-I", str(d / "engine"), str(q), "-o", str(d / "probe")], check=True); return n
def run(tag):
    out = {}
    def go(x): out[x["key"]] = [int(v) for v in re.search(r"EVALS (\d+) (\d+) (\d+)", sp.run([str(A / "bin" / ("c_" + tag) / "probe"), str(x["nodes"])], input="\n".join(x["lines"]) + "\n", capture_output=True, text=True).stderr).groups()]
    th = [threading.Thread(target=go, args=(x,)) for x in S]; [t.start() for t in th]; [t.join() for t in th]; return [sum(v[i] for v in out.values()) / 20455454 for i in range(3)]
if __name__ == "__main__":
    b = None
    for a in sys.argv[1:]:
        s, m = a.split(":"); n = make(s + m, s, m); v = run(s + m); b = b or v
        print(f"{a:16} per count: evaluations {v[0]:.4f} ({100*(v[0]/b[0]-1):+.1f}%)  quiet generations {v[1]:.4f}  capture generations {v[2]:.4f}  [{n} generators counted]", flush=True)
