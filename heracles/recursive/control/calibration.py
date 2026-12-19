"""Post hoc R04b. Can cheap inputs recover the cross-teacher sign?

After seeing Patricia's aggregate ±48 contrast: fit on archived fit d8
labels only. Predict sign(teacher - producer score), zero means no bet.
Compare shrink-to-zero, linear calibration using known scalar terms,
the 96 FE outputs, and a three-input majority table choosing ±48.
Evaluate every model on public tune and check, no selection. Local
intervention only. This is a falsifier for sign learning, not a game arm.
"""
import numpy as np

from common import OUT, ROOT, digest, lab, load, pins, save
from price import read
from diagnose import interval, difference


def batch(split):
    r=[r for r in read(split) if len(r)>7]
    scores=load(lab.DATA/"fit-leaf.json.gz" if split=="fit" else OUT/"direction.json.gz")["values"]
    y=np.array([scores[v[8]][0]-v[7][7] for v in r])
    score=np.array([v[7][7] for v in r])
    material=np.array([v[10] for v in r])
    phase=np.array([v[9] for v in r])
    q=np.frombuffer(bytes.fromhex("".join(v[11] for v in r)),np.uint8).reshape(-1,96).astype(float)
    a=np.c_[np.ones(len(y)),(phase-16)/8,score.clip(-800,800)/200,
            material.clip(-800,800)/200,(score-material).clip(-400,400)/100]
    return r,np.sign(y),score,a,q


def fit(y,a,b):
    return b@np.linalg.solve(a.T@a+20*np.eye(a.shape[1]),a.T@y)


def run():
    pins()
    _,y,_,a,q=batch("fit")
    results={}
    for split in ("tune","check"):
        rows,truth,s,b,w=batch(split)
        # freeze the original learned wiring, refit its outputs to sign.
        def code(x):
            u=np.minimum(7,(x[:,[24,80,5]]//8).astype(int))
            return u@np.array([64,8,1])
        # Majority sign with all 512 contexts unpooled,
        # not the bottlenecked R02 code. Sparse cells abstain.
        n=np.bincount(code(q),minlength=512)
        table=np.bincount(code(q),y,minlength=512)
        table[n<24]=0
        models={"shrink":-s,"scale":fit(y,a,b),"cell":table[code(w)],
                "linear":fit(y,np.c_[a,q/64],np.c_[b,w/64]),
                "squared":fit(y,np.c_[a,(q/64)**2],np.c_[b,(w/64)**2]),
                "teacher":truth}
        c=load(lab.DATA/(split+"-price.json.gz"))["values"]
        keys=[r[0] for r in rows]
        diff=np.array([difference(r[3],r[12][0][0],r[12][6][0],c) for r in rows])
        values=np.array([[difference(r[3],r[4][0],r[12][j][0],c) for j in (0,3,6)] for r in rows])
        res=results[split]={}
        for name,pred in models.items():
            pred=np.sign(pred).astype(int)
            contrast=diff*pred
            res[name]=dict(correct_equivalent=float(.5+.5*np.mean(pred*truth)),
                           abstain=int((pred==0).sum()),contrast=interval(contrast,keys),
                           vs_zero=interval(values[np.arange(len(rows)),1+pred],keys),
                           vs_scale_contrast=interval(contrast-diff*np.sign(models["scale"]),keys))
            print(split,name,round(res[name]["correct_equivalent"],3),res[name]["contrast"])
    path=OUT/"calibration.json"
    data=dict(script=digest(ROOT/"calibration.py"),results=results)
    if path.exists():
        assert load(path)==data
    else:
        save(path,data)


if __name__=="__main__":
    run()
