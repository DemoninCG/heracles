"""Kaufman's corrections on the Link C data: leave out drawn games; opponents within 200; wins and losses given equal weight."""
import json, collections, sys, numpy as np
from scipy.optimize import minimize
D=sys.path[0]+"/"; load=lambda n: map(json.loads,open(D+n))
pos={r["id"]:r for r in load("positions.jsonl")}; her=collections.defaultdict(dict)
for r in load("moves.jsonl"): her[r["engine"]][r["id"]]=r["move"]
rng=np.random.default_rng(1)
for jf in ("judge.jsonl","judge_sf10.jsonl"):
    judge={r["id"]:r["values"] for r in load(jf)}
    ids=[i for i in pos if i in judge and pos[i]["kind"]!="machine" and all(i in her[h] for h in ("h33","h36"))]
    hum=[i for i in ids if pos[i]["kind"]=="human" and pos[i]["rating"]>=2300 and abs(pos[i]["opp"]-pos[i]["rating"])<100]
    x=np.array([max(judge[i].values()) for i in hum],float).clip(-1500,1500); y=np.array([pos[i]["score"] for i in hum])
    nll=lambda t:-np.sum(y*-np.logaddexp(0,-(x/t[0]+t[1]))+(1-y)*-np.logaddexp(0,x/t[0]+t[1]))
    S=float(minimize(nll,[250,0],method="Nelder-Mead").x[0]); E=lambda c:1/(1+np.exp(-np.clip(c,-3000,3000)/S))
    A=[]
    for i in ids:
        v=judge[i]; b=E(max(v.values())); p=pos[i]
        if .05<b<.95: A.append((p["kind"]=="old",p["rating"],p["opp"] or 0,p["score"],b-E(v[p["move"]]),b-E(v[her["h33"][i]]),b-E(v[her["h36"][i]]),p["game"]))
    old,R,O,sc,own,a,c=(np.array([z[k] for z in A],float) for k in range(7)); g=np.unique([z[7] for z in A],return_inverse=True)[1]
    print("==",jf,"scale %.0f"%S,"| share of positions from draws, recent: %.2f, 1993-2003: %.2f"%tuple(np.mean(sc[old==k]==.5) for k in (0,1)))
    for k in (0,1):
        print("  ","1993-2003" if k else "recent   ","own loss  win %.4f draw %.4f loss %.4f | h36 on the same positions  %.4f %.4f %.4f"%tuple([own[(old==k)&(sc==s)].mean() for s in (1,.5,0)]+[c[(old==k)&(sc==s)].mean() for s in (1,.5,0)]))
    def rate(s,w,r):
        t=(R[s]-2400)/100; W=np.vstack([np.ones(len(s)),t]); ab=np.array([np.log((w*own[s]).sum()/(w*r[s]).sum()),-.1])
        for _ in range(40):
            m=np.exp(ab[0]+ab[1]*t)*r[s]*w; st=np.linalg.solve((W*m)@W.T,W@(w*own[s]-m)); ab=ab+st
            if abs(st).max()<1e-9: break
        return 2400-100*ab[0]/ab[1]
    def wt(s,bal):
        w=np.ones(len(s))
        if bal:                                   # equal weight for wins and losses inside each 100-point band
            b=(R[s]//100).astype(int)
            for q in np.unique(b):
                for z in (0,1):
                    m=(b==q)&(sc[s]==z); w[m]=1/max(m.sum(),1)*((b==q)&(sc[s]!=.5)).sum()/2
        return w
    for k in (0,1):
        base=old==k; near=abs(R-O)<=200
        for lab,m,bal in (("all games",base,0),("no draws",base&(sc!=.5),0),("no draws, opponent within 200",base&(sc!=.5)&near,0),("+ wins and losses balanced",base&(sc!=.5)&near,1),("draws only",base&(sc==.5),0)):
            s=np.flatnonzero(m); q=[rate(s,wt(s,bal),r) for r in (a,c)]; B=[]
            o=s[np.argsort(g[s],kind="stable")]; parts=np.split(o,np.flatnonzero(np.diff(g[o]))+1)
            for _ in range(100):
                z=np.concatenate([parts[j] for j in rng.integers(len(parts),size=len(parts))]); w=wt(z,bal); B.append([rate(z,w,r) for r in (a,c)])
            e=np.std(B,0); print("  ","1993-2003" if k else "recent   ",f"{lab:32s} n {len(s):6d}  3.3 {q[0]:.0f}+-{e[0]:.0f}  3.6 {q[1]:.0f}+-{e[1]:.0f}")
