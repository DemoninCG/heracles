import sys; sys.argv=['x']; sys.path.insert(0,'/home/corban/heracles/heracles/rating/human')
import fit as F, numpy as np
from scipy.optimize import minimize
m=F.build(lambda g:True,False)
f=lambda t:F.nll(t,m)
o=minimize(f,[2535,.6,65,3.5],method='Nelder-Mead',options=dict(maxiter=20000,maxfev=20000,xatol=1e-4,fatol=1e-8))
h=np.array([3,.01,1,.05]); e=np.diag(h); n=4
H=np.array([[(f(o.x+e[i]+e[j])-f(o.x+e[i]-e[j])-f(o.x-e[i]+e[j])+f(o.x-e[i]-e[j]))/(4*h[i]*h[j]) for j in range(n)] for i in range(n)]); V=np.linalg.inv(H)
S=m['S']; print('games',len(S),'SSDF range of games 5/50/95%%: %s'%np.percentile(S,[5,50,95]).round(), 'fit',o.x.round(2))
# (US route, UK route) on the project's FIDE scale, Anchor_Pool_Proposal 3.1 / Scale_Uncertainty section 4
R=dict(supercon=(1930,1765),fexcelp=(2006,1896),cforteb=(None,1935),cexpert=(None,1990),sfortea=(2055,1955),amsterd=(None,2034),dallas32=(None,2049),
       fdes2265=(2178,2085),alm32=(None,2135),diablo68=(2089,2102),risc2500=(None,2250),montreux=(2275,2268),port32t=(2276,2320))
rows=[]
for a,r,pr,sd in F.dedicated():
    s=F.REFIT[r]['refit']; J=np.array([1,s-2500,0,0]); p=o.x[0]+o.x[1]*(s-2500); se=(J@V@J+np.exp(2*o.x[3]))**.5
    rows.append((s,a,pr,p,se,*R[a])); 
for r in sorted(rows): print('%-9s SSDF %4.0f  prior %4.0f  from FIDE games %4.0f +- %2.0f  minus prior %+4.0f  minus US %s  minus UK %+4.0f'%(r[1],r[0],r[2],r[3],r[4],r[3]-r[2],'  - ' if r[5] is None else '%+4.0f'%(r[3]-r[5]),r[3]-r[6]))
for lo in (1900,2000,2050):
    q=[r for r in rows if r[0]>=lo]; g=np.mean([[1,r[0]-2500,0,0] for r in q],0); sh=(g@V@g)**.5
    us=[r[3]-r[5] for r in q if r[5]]; uk=[r[3]-r[6] for r in q]
    print(f'SSDF>={lo}: n {len(q)}  minus prior {np.mean([r[3]-r[2] for r in q]):+.0f}  minus US {np.mean(us):+.0f} (n {len(us)})  minus UK {np.mean(uk):+.0f}   shared error of the games line {sh:.0f}, plus scatter {np.exp(o.x[3])/len(q)**.5:.0f}')
# direct: the pool's own machines (or close kin) in AEGON
import collections
d=collections.defaultdict(list)
for g in m['G']:
    if any(k in g[2] for k in ('RISC 2500','Montreux','Portorose','Diablo','Almeria','Mach III','Brute Force','Vancouver','Lyon','Berlin','GK-2100','Sapphire')): d[g[2]].append(g)
for k,v in sorted(d.items()):
    r=np.array([g[4] for g in v]); y=np.array([g[5] for g in v]); z=lambda x:np.sum(y-1/(1+10**((r-x)/400)))
    lo,hi=1500,3200
    for _ in range(50):
        c=(lo+hi)/2; lo,hi=(c,hi) if z(c)>0 else (lo,c)
    print(f'  {k:45s} {len(v)} games, score {y.sum()}, performance {lo:.0f} +- {300/len(v)**.5:.0f}, log2 speed {np.mean([g[3] for g in v]):.2f}')
