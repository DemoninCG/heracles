"""Does the SSDF -> human conversion move with the calendar year? Adds a term c * (year - 1997) to fit.py's model (prior 0 +- 20 a year)."""
import sys; sys.argv=['x']; sys.path.insert(0,'/home/corban/heracles/heracles/rating/human')
import fit as F, numpy as np
from scipy.optimize import minimize
DY=dict(supercon=1985,fexcelp=1986,cforteb=1987,cexpert=1987,sfortea=1988,amsterd=1986,dallas32=1987,fdes2265=1988,alm32=1989,diablo68=1991,risc2500=1993,montreux=1995,port32t=1990)
def run(label,use=lambda g:True,ded=True,yr=True):
    m=F.build(use,ded); Y=np.array([g[1] for g in m['G']],float)-1997; dy=np.array([DY[d[0]] for d in m['D']],float)-1997 if ded else np.zeros(0)
    R0,d0=m['R'].copy(),m['d'].copy()
    def f(t):
        c=t[4] if yr else 0
        m['R']=R0-c*Y                      # H gains c per year
        if ded: m['d']=np.c_[d0[:,0],d0[:,1]-c*dy,d0[:,2]]
        return F.nll(t[:4],m)+(.5*(t[4]/20)**2 if yr else 0)
    x0=[2535,.7,65,3.5]+([0.] if yr else [])
    o=minimize(f,x0,method='Nelder-Mead',options=dict(maxiter=20000,maxfev=20000,xatol=1e-4,fatol=1e-7))
    n=len(x0); h=np.array([3,.01,1,.05,.3])[:n]; e=np.diag(h)
    H=np.array([[(f(o.x+e[i]+e[j])-f(o.x+e[i]-e[j])-f(o.x-e[i]+e[j])+f(o.x-e[i]-e[j]))/(4*h[i]*h[j]) for j in range(n)] for i in range(n)]); V=np.linalg.inv(H)
    c=f"  year effect {o.x[4]:+.1f}+-{V[4,4]**.5:.1f} Elo/yr" if yr else ''
    print(f"{label:38s} n {len(Y)}+{len(m['d'])} slope {o.x[1]:.2f}+-{V[1,1]**.5:.2f} H(2500 in 1997) {o.x[0]:.0f}+-{V[0,0]**.5:.0f} tau {np.exp(o.x[3]):.0f} logL {-o.fun:.1f}{c}")
    if yr: print(' '*12+'2005: '+'  '.join(f"H({s})={o.x[0]+o.x[1]*(s-2500)+8*o.x[4]:.0f}" for s in (2300,2500,2700,2900)))
run('all, no year effect',yr=False); run('all, year effect'); run('games only, no year effect',ded=False,yr=False); run('games only, year effect',ded=False)
run('games, no low confidence, year effect',lambda g:g[6]!='low',False)
run('games, without Argentina, year effect',lambda g:'Argent' not in g[0][0] and 'Mercosur' not in g[0][0],False)
