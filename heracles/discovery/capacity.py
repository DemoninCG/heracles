#!/usr/bin/env python3
"""D23. Matched QA128 student refits, hard equivalence classes and role signs."""
import ctypes as ct
import hashlib
import math
import multiprocessing as mp
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from capacity_data import (AD, DATA, HERE, WORK, INPUT, N_TRAIN, decode, digest, load, lut,
                           pin, predict, save)

ARMS = "DHWOJFU"
SEEDS = (1,2)
BATCH, EPOCHS = 4096,20
SIZE = 769*48+8*96*5+8
FILES = ("capacity.py","capacity.c")
PALETTE = np.sort(AD["NNUE_CODEBOOK"][AD["NNUE_HUFF_SYMS"]])
MID = (PALETTE[:-1]+PALETTE[1:])*.5
ACTIVE = np.array([i%64 in range(8,56) or (i//64)%6!=0 for i in range(768)])


def parts(flat):
    return (flat[:768*48].reshape(768,48),flat[768*48:769*48],
            flat[769*48:-8].reshape(8,2,48,5),flat[-8:])


def native():
    p = np.empty(SIZE,dtype="<i2")
    w,b,h,y = parts(p)
    w[:] = decode(AD)
    b[:] = AD["NNUE_B0"]
    h[:,:,:,0] = AD["NNUE_W1"].reshape(8,2,48)
    h[:,:,:,1:] = AD["NNUE_BENDS"].reshape(8,2,48,4)
    y[:] = AD["NNUE_B1"]
    return p


def reference(p):
    w,b,h,y = parts(p.astype(np.int64))
    return w,b,dict(NNUE_W1=h[:,:,:,0].ravel(),NNUE_BENDS=h[:,:,:,1:].ravel(),NNUE_B1=y)


def groups():
    for start in range(0,768,64):
        kind = start//64%6
        ids = np.arange(start,start+64)
        if kind==2:
            for color in (0,1):
                yield ids[(ids+ids//8)%2==color]
        elif kind not in (0,5):
            yield ids


def design(arm,tail):
    """Initial integer function; each parameter points to one master with sign ±1 or 0."""
    p = native()
    row,b,h,_ = parts(p)
    index = np.arange(SIZE,dtype=np.int32)
    sign = np.ones(SIZE,dtype=np.float32)
    ir,_,ih,_ = parts(index)
    sr,sb,sh,_ = parts(sign)
    sr[~ACTIVE] = 0
    if arm in "WJFU":
        for ids in groups():
            sub = np.ix_(ids,tail)
            means = row[sub].mean(0)
            row[sub] = PALETTE[np.searchsorted(MID,means)]
            ir[sub] = ir[ids[0],tail]
    if arm in "OJFU":
        for j in tail:
            # Below phase seven there is no use of the readout memo.
            diff = h[3:,0,j].astype(int)-h[3:,1,j]
            h[3:,0,j] = np.rint(.5*diff)
            h[3:,1,j] = -h[3:,0,j]
            ih[3:,1,j] = ih[3:,0,j]
            sh[3:,1,j] = -1
    if arm=="H":
        row[:,tail],b[tail],h[:,:,tail] = 0,0,0
        sr[:,tail],sb[tail],sh[:,:,tail] = 0,0,0
    np.testing.assert_array_equal(p,p[index]*sign)
    return p,index,sign


def choose(training):
    """One deterministic search; no student validation or search windows enter."""
    t0 = time.monotonic()
    rows = training[:8192]
    full = reference(design("J",list(range(48)))[0])
    delta = predict(rows,*full,terms=True)-predict(rows,*reference(native()),terms=True)
    spans = np.ptp(lut(full[2])[3:,:48],axis=2)
    original = list(range(32,48))
    assert spans[:,original].sum(1).tolist()==[23439,25657,31347,26728,27018]
    def safe(js):
        return spans[:,js].sum(1).max()<=32766
    rng = np.random.default_rng(321223)
    for tries in range(1,4097):
        uniform = sorted(rng.choice(48,16,replace=False).tolist())
        if safe(uniform):
            break
    else:
        raise ValueError("no feasible random control")
    picked,log = [],[]
    error = np.zeros(len(rows),dtype=np.int64)
    for step in range(16):
        cost = ((error[:,None]+delta)**2).sum(0)
        for j in sorted(set(range(48))-set(picked),key=lambda i:(cost[i],i)):
            ids = picked+[j]
            if not safe(ids):
                continue
            # Prune if any bucket cannot fit even its cheapest remaining lanes.
            other = sorted(set(range(48))-set(ids))
            floor = np.sort(spans[:,other],axis=1)[:,:15-step].sum(1)
            if np.any(spans[:,ids].sum(1)+floor>32766):
                continue
            picked.append(j)
            error += delta[:,j]
            log.append([j,int(cost[j]),int(spans[:,ids].sum(1).max())])
            break
        else:
            break
    menus = dict(F=original,U=uniform,J=sorted(picked) if len(picked)==16 else original)
    return dict(lanes=menus,greedy=len(picked)==16,steps=log,uniform_tries=tries,
                sse={k:int((delta[:,v].sum(1)**2).sum()) for k,v in menus.items()},
                spans={k:spans[:,v].sum(1).tolist() for k,v in menus.items()},
                seconds=round(time.monotonic()-t0,3))


def compile_kernel():
    path = WORK/"capacity.so"
    subprocess.run(["gcc","-std=c99","-Wall","-Wextra","-Werror","-fPIC","-shared","-O3",
                    "-march=native","-ffp-contract=off",HERE/"capacity.c","-lm","-o",path],check=True)
    return digest(path)


class Kernel:
    def __init__(self):
        self.lib = ct.CDLL(str(WORK/"capacity.so"))
        def ptr(t):
            return np.ctypeslib.ndpointer(dtype=t,flags="C_CONTIGUOUS")
        self.lib.expand.argtypes = [ptr("<i2"),ct.c_void_p]
        self.lib.expand.restype = None
        self.lib.evaluate.argtypes = [ptr("<i2"),ptr(INPUT),ct.c_int,ptr("u1"),ptr("<i4")]
        self.lib.evaluate.restype = None
        self.lib.loss.argtypes = [ptr("<i2"),ptr(INPUT),ptr("f"),ct.c_int,ct.c_void_p]
        self.lib.loss.restype = ct.c_double

    def test(self,p,rows):
        table = np.empty((8,96,128),dtype="<i2")
        self.lib.expand(p,table.ctypes.data)
        w,b,a = reference(p)
        np.testing.assert_array_equal(table,lut(a))
        q = np.empty((len(rows),96),dtype="u1")
        cp = np.empty(len(rows),dtype="<i4")
        self.lib.evaluate(p,rows,len(rows),q,cp)
        expected,ref = predict(rows,w,b,a)
        np.testing.assert_array_equal(expected,q)
        np.testing.assert_array_equal(ref,cp)
        return hashlib.sha256(cp.tobytes()+q.tobytes()).hexdigest()


def prob(cp,scale=628):
    return 1/(1+np.exp(-np.log(10)*cp.astype(float)/scale))


def targets(rows):
    y = prob(rows["label"],400)
    r = rows["result"]
    y = np.where(r<0,y,.88*y+.06*r)
    return np.where(rows["side"],1-y,y)


def quantize(master):
    p = np.rint(master).astype("<i2")
    p[:768*48] = PALETTE[np.searchsorted(MID,master[:768*48])]
    return p


def constraints(p,arm,tail):
    w,b,a = reference(p)
    assert np.isin(w,PALETTE).all() and not w[~ACTIVE].any()
    assert not np.any(abs(a["NNUE_BENDS"])>127)
    bound = int((abs(b)+np.sort(abs(w),axis=0)[-33:].sum(0)).max())
    table = lut(a)
    if arm=="H":
        assert not w[:,tail].any() and not b[tail].any()
        assert not table.reshape(8,2,48,128)[:,:,tail].any()
    if arm in "WJFU":
        for ids in groups():
            assert not np.ptp(w[np.ix_(ids,tail)],axis=0).any()
    spans = []
    if arm in "OJFU":
        left = table[3:,:48][:,tail]
        np.testing.assert_array_equal(left,-table[3:,48:][:,tail])
        spans = np.ptp(left,axis=2).sum(1).tolist()
    return dict(bound=bound,spans=spans,safe=bound<=8191 and max(spans,default=0)<=32766)


def train(job):
    arm,seed,tail = job
    t0 = time.monotonic()
    rows = np.load(WORK/"train.npy",mmap_mode="r")
    y = (.75*prob(rows["ref"])+.25*targets(rows)).astype("f")
    start,index,sign = design(arm,tail)
    k = Kernel()
    model = start.astype("f")
    lr = np.full_like(model,4)
    wr,br,head,_ = parts(lr)
    wr[:],br[:],head[:,:,:,1:] = .075,.075,.35
    cap = np.full_like(model,30000)
    parts(cap)[2][:,:,:,1:] = 127
    grad,m,v = [np.zeros_like(model) for _ in range(3)]
    losses = []
    rng = np.random.default_rng(seed)
    step = 0
    p = quantize(model)
    np.testing.assert_array_equal(p,start)
    k.lib.expand(p,None)
    for epoch in range(EPOCHS+1):
        losses.append(k.lib.loss(p,rows,y,len(rows),None))
        if epoch==EPOCHS:
            break
        rate = lr*(.10+.90*math.cos(math.pi*epoch/(2*(EPOCHS-1)))**2)
        for ids in rng.permutation(len(rows)).reshape(-1,BATCH):
            grad.fill(0)
            k.lib.loss(p,rows[ids],y[ids],BATCH,grad.ctypes.data)
            g = np.bincount(index,weights=grad*sign,minlength=SIZE).astype("f")
            step += 1
            m = .9*m+.1*g
            v = .999*v+.001*g*g
            model -= rate*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-13)
            np.clip(model,-cap,cap,out=model)
            model[:] = model[index]*sign
            p = quantize(model)
            k.lib.expand(p,None)
    assert np.isfinite(model).all() and np.isfinite(losses).all()
    np.testing.assert_array_equal(p,p[index]*sign)
    name = arm+str(seed)
    folder = DATA/name
    folder.mkdir()
    np.savez_compressed(folder/"model.npz",p=p)
    info = dict(arm=arm,seed=seed,tail=tail,loss=losses,steps=step,
                seconds=round(time.monotonic()-t0,3),checks=constraints(p,arm,tail),
                model=digest(folder/"model.npz"),protocol=digest(DATA/"fit.json"))
    save(folder/"fit.json",info)
    print(name,step,losses[0],losses[-1],info["checks"],info["seconds"],flush=True)


def current():
    return dict(data=digest(DATA/"data.json"),files={k:digest(HERE/k) for k in FILES})


def inputs():
    info = load(DATA/"data.json")
    assert info["inputs"]==pin() and info["train"]==digest(WORK/"train.npy")
    rows = np.load(WORK/"train.npy",mmap_mode="r")
    assert rows.dtype==INPUT and len(rows)==N_TRAIN
    return rows


def preflight():
    rows = inputs()[:4096]
    binary = compile_kernel()
    k = Kernel()
    for arm in ARMS:
        p = design(arm,list(range(32,48)))[0]
        k.test(p,rows)
        constraints(p,arm,list(range(32,48)))
    # Check every entry of the unconstrained gradient on a small batch.
    r = rows[:8]
    p = native()
    q,cp = predict(r,*reference(p))
    np.testing.assert_array_equal(cp,r["ref"])
    target = targets(r).astype("f")
    grad = np.zeros(SIZE,dtype="f")
    k.lib.expand(p,None)
    error = k.lib.loss(p,r,target,len(r),grad.ctypes.data)
    pred = prob(cp)
    np.testing.assert_allclose(error,np.mean((pred-target)**2),rtol=2e-5)
    expect = np.zeros(SIZE)
    w,b,h,y = parts(expect)
    knots = np.array([0,16,32,64,96,128])
    for row,x,pr,z in zip(r,q,pred,target,strict=True):
        u = 2*(pr-z)*pr*(1-pr)*np.log(10)/(628*16*len(r))
        bucket = row["bucket"]
        y[bucket] += u
        for i,c in enumerate(x.tolist()):
            side,j = divmod(i,48)
            v = parts(p)[2][bucket,side,j]
            h[bucket,side,j] += u*np.r_[c*c/16384,[np.interp(c,knots,e) for e in np.eye(6)[1:-1]]]
            if 0<c<127:
                d = np.r_[0,v[1:],0].astype(int)
                t = np.searchsorted(knots,c,side="right")
                slope = (d[t]-d[t-1])/(knots[t]-knots[t-1])+int(v[0])*c/8192
                ids = row["x"][side]
                w[ids[ids<768],j] += u*slope
                b[j] += u*slope
    np.testing.assert_allclose(grad,expect,rtol=1e-4,atol=2e-10)
    print("PASS integer and gradient preflight",binary)


def fit():
    t0 = time.monotonic()
    data = inputs()
    info = current()
    info.update(compiled=compile_kernel(),selection=choose(data),batch=BATCH,epochs=EPOCHS,
                n=N_TRAIN,arms=ARMS,seeds=list(SEEDS),workers=7)
    save(DATA/"fit.json",info)
    print(info,flush=True)
    lanes = info["selection"]["lanes"]
    with mp.get_context("spawn").Pool(info["workers"]) as pool:
        pool.map(train,[(k,s,lanes.get(k,lanes["J"])) for s in SEEDS for k in ARMS])
    save(DATA/"elapsed.json",dict(seconds=round(time.monotonic()-t0,3)))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if sys.argv[1:]==["preflight"]:
        preflight()
    elif sys.argv[1:]==["fit"]:
        fit()
    else:
        raise SystemExit("expected preflight or fit")
