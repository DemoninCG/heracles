"""decide6.py R6.design.json R6.jsonl [PRICES]: the rules of plan-R6.md. PRICES: lines 'name level cost%' = Mac time of moving from the present value to that level (positive = slower)."""
import json, math, sys
from pathlib import Path
import numpy as np, tnfact as T, factorial as F
NOW = dict(malus=6, nmpg=20, qdelta=240, contb=6, qlz=560, lmpn=-1, lmrb=145, asp=9, rfpi=45, nmpx=5, seec=87, hbm=24, corrg=16, lmrh=10, age=3, rfp=99, hprune=1107, seeq=36, lazy=542, lmrd=659, hbx=1318, qmargin=31, sef=4, sed=20,
           semin=6, sen=2, iir=4, ared=12, caph=8, corrb=8, aspg=5, lmpi=0, fhb=0, lmrl=3, lmrq=0, lmpd=4, cxd=63, nmpmin=3, aspb=0, aspd=0, imp4=0, kred=1, pvr=1, chr=1, cmat=0)
ADD, REMOVE = "fhb lmrl lmrq lmpd cxd nmpmin aspb aspd imp4 cmat LMRC TTPV EVQ PCM".split(), "kred pvr chr".split()
d = json.loads(Path(sys.argv[1]).read_text()); by = T.load(Path(sys.argv[2])); assert len(by) == d["lines"][1] - d["lines"][0], f"only {len(by)} pairs: the plan forbids an interim look"
x = np.array([v[0][1] for v in by.values()], float); y = np.array([(v[0][3] + v[1][3]) / 2 for v in by.values()]); e, s = F.fit(x, y)
price = {(a, b): float(c) for a, b, c in (l.split()[:3] for l in open(sys.argv[3]) if l.strip())} if len(sys.argv) > 3 else {}
for (k, v), E, S in sorted(zip(d["levels"].items(), e, s), key=lambda t: -abs(t[1] / t[2])):
    if v[0] == "rule" or k in ADD + REMOVE: z = E / S; print(f"{k:8} {'on - off' if v[0] == 'rule' else f'{v[1]} - {v[0]}, now {NOW[k]}':22} {E:+6.2f} +- {S:.2f} z {z:+.2f}"); continue
    lo, hi = v; up = E > 0; best, now = (hi if up else lo), NOW[k]; share = (best - now) / (hi - lo)      # part of the measured step from the present value to the better level
    c = price.get((k, str(best)), 0) * 2 / abs(share) if share else 0; net = abs(E) - c; z = net / S; h = now + (best - now) / 2; h = math.floor(h) if best > now else math.ceil(h)
    print(f"{k:8} {lo}..{hi}, now {now:<6} {E:+6.2f} +- {S:.2f} z {E / S:+.2f}  net {net:+.2f} z {z:+.2f} -> {best if z >= 2 else h if z >= 1 else now}")
