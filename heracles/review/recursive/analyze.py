"""All numbers quoted in docs/RECURSIVE_REVIEW.md. Reads R01 evidence read-only,
plus jitter-{fit,tune}.json.gz from run_jitter.py and (optionally) R02 models.json."""
import gzip, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
EV = HERE.parents[1]/"recursive/evidence"
EDITS = [-48,-16,-4,0,4,16,48]

def load(split):
    rows = [r for r in json.loads(gzip.open(EV/f"{split}.json.gz").read()) if len(r)>7]
    prices = json.loads(gzip.open(EV/f"{split}-price.json.gz").read())["values"]
    def util(h,m):
        v = prices.get("moves "+h+" "+m)
        return None if v is None else 0.5 if v[-1]=="bound" else 1-v[1]
    return rows, util

def report(split):
    rows, util = load(split)
    print(f"\n=== {split}: {len(rows)} traced decisions")
    Y = np.zeros((len(rows),7)); deep_agree = np.zeros(len(rows),bool)
    for i,r in enumerate(rows):
        res = [x[0] for x in r[12]]
        deep_agree[i] = r[4][0]==r[5][0]
        if len(set(res))>1:
            u = [util(r[3],m) for m in res]; Y[i] = np.array(u)-u[3]
    chg = np.array([[x[0]!=r[4][0] for x in r[12]] for r in rows])
    print("any edit changes move: %.1f%%" % (100*chg.any(1).mean()))
    print("1536 agrees with 16384:", round(100*deep_agree.mean(),1),"%")
    print("constant edit, mean gain pp/decision:", dict(zip(EDITS,(100*Y.mean(0)).round(3))))
    best = Y.max(1)
    print("per-decision oracle best edit pp: %.3f (worst %.3f)" % (100*best.mean(),100*Y.min(1).mean()))
    print("share of oracle gain where 1536!=16384: %.1f%%" % (100*best[~deep_agree].sum()/best.sum()))
    m = (Y[:,0]!=0)|(Y[:,6]!=0)
    print("corr(u[-48],u[+48]) on changed: %.3f (n=%d)" % (np.corrcoef(Y[m,0],Y[m,6])[0,1],m.sum()))
    # where do changed moves go?
    cat = {"to16k":[], "away":[], "third":[]}
    for r in rows:
        base, deep = r[4][0], r[5][0]
        for x in r[12]:
            if x[0]==base: continue
            k = "away" if base==deep else "to16k" if x[0]==deep else "third"
            u, ub = util(r[3],x[0]), util(r[3],base)
            cat[k].append(u-ub)
    for k,v in cat.items():
        print(f"edit changed move -> {k:6s}: n={len(v):5d} mean {100*np.mean(v):+.2f} pp (se {100*np.std(v)/np.sqrt(len(v)):.2f})")
    # null control
    p = HERE/f"jitter-{split}.json.gz"
    if not p.exists(): return
    jit = {tuple(r[:3]):r[3] for r in json.loads(gzip.open(p).read())}
    arms = {}
    for r in rows:
        j = jit[tuple(r[:3])]; base, deep = r[4][0], r[5][0]
        assert j[2][0]==base and j[5][0]==deep
        moves = {"budget-128":j[0][0],"budget-64":j[1][0],"budget+64":j[3][0],"budget+128":j[4][0]}
        for e,x in zip(EDITS,r[12]):
            if e: moves[f"eval{e:+d}"] = x[0]
        ub = util(r[3],base)
        for a,mv in moves.items():
            s = arms.setdefault(a,dict(n=0,chg=0,to16k=0,away=0,third=0,u=[]))
            s["n"] += 1
            if mv==base: continue
            s["chg"] += 1
            s["away" if base==deep else "to16k" if mv==deep else "third"] += 1
            u = util(r[3],mv)
            if u is not None: s["u"].append(u-ub)
    print(f"{'arm':11s} {'chg%':>6s} {'to16k':>6s} {'away':>5s} {'3rd':>5s} {'priced':>6s} {'meanU':>7s}")
    for a,s in arms.items():
        print(f"{a:11s} {100*s['chg']/s['n']:6.2f} {s['to16k']:6d} {s['away']:5d} {s['third']:5d} {len(s['u']):6d} {100*np.mean(s['u']):+7.2f}")

for s in ("fit","tune"): report(s)
mj = EV/"models.json"
if mj.exists():
    print("\nR02 menu (fold = held-out single-site gain, pp/decision):")
    for k,v in json.loads(mj.read_text())["menu"].items():
        print(f"  {k:10s} {','.join(v['features']):22s} train {v['train']:+.3f} fold {v['fold']:+.3f} edit% {v['edit']:.1f}")
