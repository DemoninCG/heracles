"""R04c exploratory scale control, specified after seeing the scales disagree.

Subtract a cross-fitted median teacher-minus-X01 residual by signed score
bin, then choose the ±48 direction. The bin grid is 16 cp with end bins
from |score|>=256. Learn sign using centered d8 fit, test centered Patricia
on other pairs. No attempt to tune bin width or ridge on the outcomes.
"""
import numpy as np

from calibration import batch, fit
from common import OUT, ROOT, digest, lab, load, pins, save
from diagnose import difference, interval
from price import read


def centered(split):
    r,raw,s,a,q=batch(split)
    scores=load(lab.DATA/"fit-leaf.json.gz" if split=="fit" else OUT/"direction.json.gz")["values"]
    z=np.array([scores[v[8]][0] for v in r])-s
    key=np.array([v[0] for v in r])
    price=load(lab.DATA/(split+"-price.json.gz"))["values"]
    d=np.array([difference(v[3],v[12][0][0],v[12][6][0],price) for v in r])
    bins=np.sign(s)*np.minimum(16,abs(s)//16)
    correction=np.zeros(len(z))
    for half in (0,1):
        for k in set(bins):
            take=(bins==k)&(key%2==half)
            other=(bins==k)&(key%2!=half)
            if take.any():
                assert other.any()
                correction[take]=np.median(z[other])
    y=np.sign(z-correction)
    rec={"shrinking":float((raw*np.sign(s)<0).mean()),"expanding":float((raw*np.sign(s)>0).mean()),
         "bins":[],"centered":interval(y*d,key),"coarse":interval(np.sign(correction)*d,key)}
    for lo,hi in [(0,50),(50,100),(100,200),(200,400),(400,800)]:
        m=(s!=0)&(abs(s)>=lo)&(abs(s)<hi)
        rec["bins"].append([lo,hi,int(m.sum()),float(np.median(abs(s[m]))),
                            float(np.median(np.sign(s[m])*(s[m]+z[m])))])
    return rec,y,a,q,d,key


if __name__=="__main__":
    pins()
    res,y,a,q,_,_=centered("fit")
    result={"fit":res}
    for split in ("tune","check"):
        rec,t,b,w,delta,k=centered(split)
        for name,features,x in [("scale",a,b),("squared",np.c_[a,(q/64)**2],np.c_[b,(w/64)**2])]:
            p=np.sign(fit(y,features,x))
            rec[name]=dict(agreement=float(.5+.5*np.mean(t*p)),contrast=interval(p*delta,k))
        result[split]=rec
    p=OUT/"center.json"
    obj=dict(script=digest(ROOT/"center.py"),results=result)
    if p.exists():
        assert load(p)==obj
    else:
        save(p,obj)
    for k,v in result.items():
        print(k,v["centered"],v["coarse"],v.get("squared"))
