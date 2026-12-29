import json,sys,collections,numpy as np
D=sys.argv[1]; J=sys.argv[2]; SCALE=float(sys.argv[3]) if len(sys.argv)>3 else 125
L=lambda f:map(json.loads,open(f))
pos={r['id']:r for r in L(D+'/positions.jsonl')}; judge={r['id']:r['values'] for r in L(J)}
her=collections.defaultdict(dict)
for r in L(D+'/moves.jsonl'): her[r['engine']][r['id']]=r['move']
E=lambda c:1/(1+np.exp(-np.clip(c,-3000,3000)/SCALE))
rows=[]
for i,v in judge.items():
    b=E(max(v.values()))
    if not .05<b<.95: continue
    p=pos[i]
    rows.append((p['kind'],p['who'],p['rating'] or 0,p['game'],b-E(v[p['move']]),b-E(v[her['h33'][i]]),b-E(v[her['h36'][i]])))
kind=np.array([r[0] for r in rows]);who=np.array([r[1] for r in rows]);rat=np.array([r[2] for r in rows],float);game=np.unique([r[3] for r in rows],return_inverse=True)[1]
own,a,b=(np.array([r[k] for r in rows]) for k in (4,5,6)); rng=np.random.default_rng(1)
print(len(rows),'positions')
def curve(s,ref):
    t=(rat[s]-2400)/100; w=np.vstack([np.ones(len(s)),t]); ab=np.array([np.log(own[s].sum()/ref[s].sum()),-.1])
    for _ in range(40):
        m=np.exp(ab@w)*ref[s]; st=np.linalg.solve((w*m)@w.T,w@(own[s]-m)); ab=ab+st
        if abs(st).max()<1e-9: break
    return ab
def res(mask):
    idx=np.flatnonzero(mask); o=idx[np.argsort(game[idx],kind='stable')]; parts=np.split(o,np.flatnonzero(np.diff(game[o]))+1)
    return lambda: np.concatenate([parts[j] for j in rng.integers(len(parts),size=len(parts))])
f=json.load(open("/home/corban/chessmaster/eval/runs/anchor_rr_chess/fit_27nov_human_b/ratings.json")); prior=dict(zip(f['anchors'],zip(f['prior_mean'],f['prior_sd'])))
A=json.load(open("/home/corban/heracles/heracles/rating/uscf/anchors.json")); prior={w:(A[w]["fide_era"],A[w]["se"]) for w in A}
ref=(a+b)/2; N=150
for k in ('old','human'):
    m=kind==k; r=res(m); cs=[]
    H=[]
    def her_r(s): 
        out=[]
        for z in (a,b):
            c=curve(s,z); out.append(2400-100*c[0]/c[1])
        return out
    s0=np.flatnonzero(m); h0=her_r(s0); hb=[]
    c0=curve(s0,ref); mb={w:[] for w in prior}; rm={w:res(who==w) for w in prior}
    Rq=lambda c,q:2400+100*(q-c[0])/c[1]
    q=lambda s:np.log(own[s].sum()/ref[s].sum())
    m0={w:Rq(c0,q(np.flatnonzero(who==w))) for w in prior}
    for _ in range(N):
        s=r(); hb.append(her_r(s)); c=curve(s,ref)
        for w in prior: mb[w].append(Rq(c,q(rm[w]())))
    hb=np.array(hb)
    print(f"\n{k} curve slope {c0[1]:.3f}/100:  h33 {h0[0]:.0f}+-{hb[:,0].std():.0f}  h36 {h0[1]:.0f}+-{hb[:,1].std():.0f}  gain {h0[1]-h0[0]:.0f}+-{(hb[:,1]-hb[:,0]).std():.0f}")
    W=list(prior); X=np.array([prior[w][0] for w in W]); est=np.array([m0[w] for w in W]); se=np.array([np.std(mb[w]) for w in W]); sp=np.array([prior[w][1] for w in W])
    for w,x,e,s in zip(W,X,est,se): print(f"  {w:16s} known {x:.0f}  move quality {e:.0f}+-{s:.0f}  diff {e-x:+.0f}")
    v=1/(se**2+sp**2); d=est-X; B=np.array(list(mb.values())).T
    print(f"  mean diff {np.sum(d*v)/v.sum():+.0f}+-{v.sum()**-.5:.0f}; top 7 machines {np.sum((d*v)[-7:])/v[-7:].sum():+.0f}+-{v[-7:].sum()**-.5:.0f}; corr {np.corrcoef(est,X)[0,1]:.2f}; slope {np.polyfit(X,est,1,w=v**.5)[0]:.2f}")
