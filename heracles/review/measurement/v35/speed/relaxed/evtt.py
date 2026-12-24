"""How many network evaluations happen at nodes whose table bound alone gives the reverse-futility cutoff?"""
import re, sys, threading, subprocess as sp
import evals as V
d = V.A / "bin/e_tt"; V.make("tt")
s = (d / "engine/search.c").read_text(); e = (d / "engine/eval.c").read_text()
a = "            static_eval = eval_position(b);\n"; assert s.count(a) == 1
s = s.replace(a, '''            { extern unsigned long rx_ne, rx_k[8]; unsigned long n0 = rx_ne; static_eval = eval_position(b);
              if (rx_ne != n0) { int z = !pv_node && !excl; rx_k[0]++; if (z) { rx_k[1]++; if (tte) { Score ts = tt_score_to_search(tte->score, ply); int fl = TT_FLAG(tte);
                  rx_k[2]++; if (fl != TT_UPPER && depth <= 6 && ts - RFP_MARGIN[depth] >= beta) { rx_k[3]++; if (static_eval <= ts) rx_k[4]++; }
                  if (fl != TT_LOWER && ts <= alpha - 200) rx_k[5]++; } } } }
''')
e = e.replace("static unsigned long rx_ne;", "unsigned long rx_ne, rx_k[8];").replace('fprintf(stderr, "EVALS %lu\\n", rx_ne);', 'fprintf(stderr, "EVALS %lu\\nK %lu %lu %lu %lu %lu %lu\\n", rx_ne, rx_k[0], rx_k[1], rx_k[2], rx_k[3], rx_k[4], rx_k[5]);')
(d / "engine/search.c").write_text(s); (d / "engine/eval.c").write_text(e)
sp.run(["gcc", "-O2", "-std=c99", "-w", "-DRELEASE_PROBE", *V.build.FLAGS, "-DR1=2", "-I", str(d / "engine"), str(d / "probe.c"), "-o", str(d / "probe")], check=True)
out = {}
def go(x): r = sp.run([str(d / "probe"), str(x["nodes"])], input="\n".join(x["lines"]) + "\n", capture_output=True, text=True); out[x["key"]] = list(map(int, re.search(r"\nK (.*)", r.stderr)[1].split()))
th = [threading.Thread(target=go, args=(x,)) for x in V.S]; [t.start() for t in th]; [t.join() for t in th]
n = [sum(v[i] for v in out.values()) / 20455454 for i in range(6)]
for l, x in zip(("main-search evaluations", "  zero window", "  with a table entry", "  bound alone cuts", "    and evaluation is not higher", "  upper bound 200 below alpha"), n): print(f"{l:34} {x:.4f} per count")
