"""Slope of USCF - FIDE against strength without regression artefacts: strength taken from the same player's ratings in ANOTHER year."""
import sys; sys.path.insert(0,'/home/corban/heracles/heracles/rating/uscf')
import numpy as np, uscf
P=uscf.pairs('/home/corban/heracles/heracles/rating/uscf/pairs_86_91.csv'); D={}
for y,n,f,u,t in P:
    if abs(u-f)<300: D[(n,y)]=(f,u)
rng=np.random.default_rng(2)
for lag in (1,2,3):
    rows=[]
    for (n,y),(f,u) in D.items():
        for z in (y-lag,y+lag):
            if (n,z) in D: g,v=D[(n,z)]; rows.append((n,y,(g+v-55)/2,u-f,f))
    names=np.unique([r[0] for r in rows]); X=np.array([[r[2],r[3]] for r in rows],float); nm=np.array([r[0] for r in rows])
    print('lag',lag,'pairs',len(rows),'players',len(names))
    print('   by strength in the other year:',' '.join(f'{lo}: {X[s,1].mean():+.0f} (n {s.sum()})' for lo in range(2200,2650,50) for s in [(X[:,0]>=lo)&(X[:,0]<lo+50)] if s.sum()>9))
    for lo in (2200,2275,2325):
        s=X[:,0]>=lo; b=np.polyfit((X[s,0]-2300)/100,X[s,1],1); B=[]
        idx={k:np.flatnonzero(s&(nm==k)) for k in names}; ks=[k for k in names if len(idx[k])]
        for _ in range(200):
            q=np.concatenate([idx[ks[i]] for i in rng.integers(len(ks),size=len(ks))]); B.append(np.polyfit((X[q,0]-2300)/100,X[q,1],1))
        e=np.std(B,0); print(f'   from {lo}: at 2300 {b[1]:+.0f}+-{e[1]:.0f}, slope {b[0]:+.0f}+-{e[0]:.0f} per 100')
