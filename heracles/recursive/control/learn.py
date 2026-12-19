"""R05: exact finite bottleneck fitting, out-of-fold structure search and routing."""
from itertools import combinations
import sys
import time

import numpy as np
from common import OUT, ROOT, digest, load, pins, save
from proposals import FACTS, authors, run
import study

MODEL=OUT/"gates.json"
# Four contexts for the last fact. A symbol represents one of 16 Boolean
# functions of that fact. Include an explicit "never" code for sparse rows.
PATTERNS=(np.arange(16)[:,None] >> np.arange(4)) & 1
DICTIONARIES=np.array([(0,*c) for c in combinations(range(1,16),3)])
MIN=24
PRIOR=1.5


def signals(e):
    def cut(x,*bins):
        return np.searchsorted(bins,x,side="right")
    def checked(x):
        return np.where(e[9],3,x)
    diff=e[14]-e[17]
    x=dict(depth=cut(e[5],4,5,6),ply=cut(e[6],2,3,4),order=cut(e[7],2,3,4),
           source=e[12]*2+e[11],state=checked(e[10]),reply=e[9]*2+e[11],
           phase=cut(e[13],6,12,18),raise_=cut(e[14]-e[15],8,24,64),
           room=cut(e[16]-e[14],8,24,64),abs=cut(abs(e[14]),32,96,256),
           swing=checked(cut(e[14]-e[18],-48,48)),
           surprise=checked(cut(abs(diff),24,80)),ahead=checked(cut(diff,-24,24)),
           cache=e[12]*2+e[10])
    x["raise"]=x.pop("raise_")
    assert x.keys()==FACTS.keys() and all(v.min()>=0 and v.max()<=3 for v in x.values())
    return x


class Batch:
    def __init__(self,split):
        info=load(OUT/(split+"-tail.json.gz"))
        assert info["inputs"]["study.py"]==digest(ROOT/"study.py")
        assert info["meta"]==study.verify(info["rows"],split)
        rows=[r for r in info["rows"] if r[5]]
        self.pair=np.array([r[0] for r in rows])
        self.e=e=np.array([r[6] for r in rows]).T
        self.x=signals(e)
        (a,s,w),(b,t,z)=[np.array([r[k] for r in rows]).T for k in (7,8)]
        self.work,self.cut=w,z
        self.miss=(a!=e[19]) & (b==e[19])
        self.false=(a==e[19]) & (b!=e[19])
        self.change=(a!=b) | (s!=t)
        self.delta=abs(np.minimum(s,e[16])-np.minimum(t,e[16]))
        self.pay=(w-z)/(w+z+32) - .75*(a!=b) - np.minimum(1.,self.delta/48)

    def address(self,f):
        x=self.x[f[0]]
        for a in f[1:]:
            x=x*4+self.x[a]
        return x

    def report(self,gate):
        a=gate.astype(bool)
        return dict(n=len(a),reduce=int(a.sum()),pay=float(self.pay[a].sum()/len(a)),
                    changed=int(self.change[a].sum()),miss=int(self.miss[a].sum()),
                    false=int(self.false[a].sum()),big=int((self.delta[a]>=24).sum()),
                    work=int(self.work.sum()),saved=int((self.work[a]-self.cut[a]).sum()))


def solve(n,y):
    # A selected raw joint address pays the same prior whichever code
    # represents it. Do not activate an address with <24 examples.
    value=np.where(n>=MIN,y-PRIOR,-1e8)
    if len(n)<64:
        return dict(outer=(value>0).astype(int).tolist())
    payoff=value.reshape(16,4)@PATTERNS.T
    # 455 dictionaries. For each, each of 16 rows independently picks
    # the best allowed response vector. Zero wins ties. Then enumerate
    # the dictionaries, including ones with unused symbols.
    sets=payoff.T[DICTIONARIES]
    best=int(sets.max(1).sum(1).argmax())
    idx=DICTIONARIES[best]
    return dict(inner=sets[best].argmax(0).tolist(),outer=PATTERNS[idx].ravel().tolist())


def gate(p,addr):
    if "inner" in p:
        addr=4*np.array(p["inner"])[addr//4]+addr%4
    return np.array(p["outer"])[addr]


def fit(b,f):
    address=b.address(f)
    n=4**len(f)
    idx=address+n*(b.pair%4)
    num=np.bincount(idx,minlength=4*n).reshape(4,n)
    vals=np.bincount(idx,weights=b.pay,minlength=4*n).reshape(4,n)
    all_n,all_v=num.sum(0),vals.sum(0)
    program=solve(all_n,all_v)
    table=gate(program,np.arange(n))
    assert np.all(all_n[table==1]>=MIN)
    oof=np.zeros(len(idx),int)
    for i in range(4):
        mask=b.pair%4==i
        p=solve(all_n-num[i],all_v-vals[i])
        oof[mask]=gate(p,address[mask])
    return dict(features=list(f),**program,fit=b.report(table[address]),fold=b.report(oof))


def train():
    locks=pins()
    tic=time.monotonic()
    b=Batch("fit")
    names=list(FACTS)
    options=[[a] for a in names]+[list(p) for p in combinations(names,2)]
    options+=[[a,c,d] for a,c in combinations(names,2) for d in names if d not in (a,c)]
    results=[fit(b,f) for f in options]
    best=lambda n:max((p for p in results if len(p["features"])==n),key=lambda p:p["fold"]["pay"])
    proposed=dict(single=best(1),pair=best(2),synth=best(3))
    for name,f in authors():
        proposed[name]=fit(b,f)
    # No further training or structure choice on tune.
    menu,aliases={},{}
    t=Batch("tune")
    for k,p in proposed.items():
        pattern=np.r_[gate(p,b.address(p["features"])),gate(p,t.address(p["features"]))]
        duplicate=next((name for name,m in menu.items()
                        if np.array_equal(pattern,np.r_[gate(m,b.address(m["features"])),
                                                       gate(m,t.address(m["features"]))])),None)
        if duplicate:
            aliases[k]=duplicate
            continue
        p["tune"]=t.report(gate(p,t.address(p["features"])))
        menu[k]=p
    save(OUT/"enumeration.json.gz",results)
    locks.update({p.name:digest(p) for p in [ROOT/"R05.md",ROOT/"learn.py",
                 OUT/"enumeration.json.gz",OUT/"fit-tail.json.gz",OUT/"tune-tail.json.gz"]})
    def controls(batch):
        return dict(always=batch.report(np.ones(len(batch.pair))),d4=batch.report(batch.e[5]>=4))
    save(MODEL,dict(locks=locks,minimum=MIN,prior=PRIOR,seconds=round(time.monotonic()-tic,3),
         tested=len(results),menu=menu,aliases=aliases,fit=controls(b),tune=controls(t)))
    print(len(results),aliases,controls(t))
    for k,p in menu.items():
        print(k,p["features"],p["fold"]["pay"],p["tune"])


def route():
    menu=load(MODEL)["menu"]
    intro="""Pick the learned chess search program most likely to beat the original
engine in games at a short fixed count, without knowing who proposed it.
Each may reduce remaining depth by 1 for all remaining siblings after the
first qualifying non-cutting alpha raise at a non-root principal variation
node (depth 3 to 11). It also lowers depth stored in TT. One or two
features use a single table; in triples the first two feed a 2-bit latent
code then combined with third to choose. Each selected entry must save work
after a penalty for changing what original search would return. Signals:
"""+"\n".join(f"{k}: {v}" for k,v in FACTS.items())+"""
On one completed node per training search (16k counts), individually
reduced versus full. Fit folds hold out openings for table parameters.
Search over structures used the fold scores. Tune uses other openings.
Deployment acts simultaneously at EVERY eligible site. Score is proxy,
not Elo: higher better, per example = saved counts/(sum counts + 32)
minus .75 for changed move minus min(1, absolute score change / 48).
Tune shown as % eligible nodes reduced, % of total tail counts saved,
% of all sampled nodes changing move or score, % with >=24cp change.
ID wiring fold_score tune_score reduce% saved% changed% large%"""
    jobs={}
    for i in range(2):
        names=list(menu)[::1-2*i]
        ids=dict(zip(["D7","P4","T8","Y2","H5"][:len(menu)],names,strict=True))
        lines=[intro]
        for label,k in ids.items():
            p=menu[k]
            t=p["tune"]
            stats=[p["fold"]["pay"],t["pay"],t["reduce"]*100/t["n"],100*t["saved"]/t["work"],
                   t["changed"]*100/t["n"],t["big"]*100/t["n"]]
            lines.append(label+" "+",".join(p["features"])+" "+" ".join(f"{v:.5f}" for v in stats))
        for a in ("D","G2","L"):
            jobs[f"{a}-{i}"]=dict(arm=a,text="\n".join(lines),choices=list(ids),
                instruction="Which program is likeliest to improve actual chess play? Pick one ID.")
        save(OUT/f"order-{i}.json",ids)
    run("routes",jobs)


if __name__=="__main__":
    for cmd in sys.argv[1:]:
        {"train":train,"route":route}[cmd]()
