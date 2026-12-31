"""Do the judges change their minds with five times the search? 1,500 positions, the same moves: 200,000 nodes (judge.jsonl, ccrl_values.jsonl) against 1,000,000 (here).

Marks made with ../judge.py POSITIONS MOVES OUT 12 1000000 ENGINE. Writes deepraw.json, the raw ratings used by ../../scales.py.   python compare.py"""
import json,sys,collections,numpy as np
from pathlib import Path
sys.argv=['x']; H=str(Path(__file__).resolve().parents[2])+'/'; sys.path.insert(0,H+'moves'); import ccrl_line as L, quick as Q
load=lambda f:[json.loads(l) for l in open(f)]; D=H+'moves/ccrl_deep/'
P={r['id']:r for r in load(D+'positions.jsonl')}; mv=collections.defaultdict(dict)
for r in load(D+'moves.jsonl'): mv[r['engine']][r['id']]=r['move']
R=json.load(open(H+'moves/ccrl_line.json')); C={e:L.CCRL[e][0] for e in R['sf19']}; E=sorted(C,key=C.get); rng=np.random.default_rng(3)
new=collections.defaultdict(dict)
for r in load(H+'moves/ccrl_values.jsonl'): new[r['judge'],r['id']][r['move']]=r['value']
par={'sf19':(125,-.1175,'judge.jsonl'),'sf10':(119,-.0962,'judge_sf10.jsonl')}; deepraw={}
def slope(own,base,t):       # human loss = base*exp(a+b t)
    a=np.array([0.,-.1]); X=np.c_[np.ones(len(t)),t]
    for _ in range(50): m=base*np.exp(X@a); a=a+np.linalg.solve((X.T*m)@X,X.T@(own-m))
    return a[1]
B={r['id']:r['base'] for r in load(H+'moves/baseline.jsonl')}
best_agree={}
for j,(sc,sl,f) in par.items():
    sh={r['id']:dict(r['values']) for r in load(H+'moves/'+f) if r['id'] in P}
    for i in sh: sh[i].update({m:v for m,v in new[j,i].items() if m not in sh[i]})
    dp={r['id']:r['values'] for r in load(D+j+'.jsonl')}; ex=lambda v:float(Q.expect(v,sc)); ids=[]; W={'s':[], 'd':[]}
    for i in P:
        if i not in sh or not .05<ex(max(sh[i].values()))<.95: continue
        ids.append(i)
        for k,J in (('s',sh),('d',dp)): b=ex(max(J[i].values())); W[k].append([b-ex(J[i][m]) for m in [P[i]['move']]+[mv[e][i] for e in E]])
    s,d=np.array(W['s']),np.array(W['d']); n=len(ids); t=np.array([(P[i]['rating']-2400)/100 for i in ids]); base=np.array([B.get(i,.028) for i in ids])
    k=np.vstack([np.arange(n),rng.integers(n,size=(2000,n))]); rate=lambda x:100*np.log(x[k][:,:,1:].sum(1)/x[k][:,:,:1].sum(1))/sl
    ds=rate(d)-rate(s); her=ds[:,[E.index('h33'),E.index('h36')]].mean(1)
    ss,sd=slope(s[:,0],base,t),slope(d[:,0],base,t); bs=[slope(d[q,0],base[q],t[q])-slope(s[q,0],base[q],t[q]) for q in k[1:200]]
    print(f"== {j}: {n} positions; mean human loss shallow {s[:,0].mean():.4f} deep {d[:,0].mean():.4f}; human slope shallow {ss:+.3f} deep {sd:+.3f} (change {sd-ss:+.3f}+-{np.std(bs):.3f})")
    print('   engine            CCRL raw(full, shallow)  change with 5x search   deep raw   loss shallow->deep')
    deepraw[j]={}
    for q,e in enumerate(E): deepraw[j][e]=R[j][e]['raw']+ds[0,q]; print(f"   {e:16s} {C[e]}  {R[j][e]['raw']}   {ds[0,q]:+5.0f} +- {ds[1:,q].std():.0f}  (against Heracles {ds[0,q]-her[0]:+5.0f} +- {(ds[1:,q]-her[1:]).std():.0f})  {deepraw[j][e]:.0f}   {s[:,q+1].mean():.4f} -> {d[:,q+1].mean():.4f}")
    if j=='sf19': keep=(ids,d)
print('== gap SF10-SF19, shallow -> deep:',{e:f"{R['sf10'][e]['raw']-R['sf19'][e]['raw']:+d} -> {deepraw['sf10'][e]-deepraw['sf19'][e]:+.0f}" for e in E})
for j in par:
    for lab,S in (('five',[e for e in E if e[:2]!='h3']),('seven',E)):
        for tag,raw in (('shallow',{e:R[j][e]['raw'] for e in E}),('deep',deepraw[j])):
            c=np.array([C[e] for e in S],float); y=np.array([raw[e] for e in S],float); q,V,s=L.line(c,y,np.full(len(S),32.),1); v=lambda x:((x-2600)/400)**np.arange(2.)
            print(j,lab,tag,'slope %.2f+-%.2f scatter %.0f'%(q[1]/400,V[1,1]**.5/400,s),{x:'%.0f+-%.0f'%(v(x)@q,(v(x)@V@v(x))**.5) for x in (2300,2700,2950)}, '' if lab=='seven' else 'h33 %+.0f h36 %+.0f off'%(raw['h33']-v(2312)@q,raw['h36']-v(2697)@q))
# FIDE today, with Heracles 3.3 and 3.6 at the 2377 and 2646 of combine.py; scales.py has the final version
r=deepraw['sf19']; k=(2646-2377)/(r['h36']-r['h33']); f={e:2377+k*(r[e]-r['h33']) for e in E}; line=lambda c:2377+269/385*(c-2312)
print('FIDE today, deep SF19:',{e:(round(f[e]),'%+.0f'%(f[e]-line(C[e]))) for e in E})
c=np.array([C[e] for e in E],float); y=np.array([f[e] for e in E])
for deg in (1,2):
    q,V,s=L.line(c,y,np.full(7,27.),deg); v=lambda x:((x-2600)/400)**np.arange(deg+1.); print('seven, degree',deg,'slope %.3f+-%.3f icpt %+.0f scatter %.0f'%(q[1]/400,V[1,1]**.5/400,q[0]-6.5*q[1],s),{x:'%.0f+-%.0f'%(v(x)@q,(v(x)@V@v(x))**.5) for x in (2300,2700,2950,3649)},'' if deg==1 else 'bend %+.0f+-%.0f'%(q[2],V[2,2]**.5))
json.dump(deepraw,open(D+'deepraw.json','w'))
