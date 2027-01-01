"""Fit hierarchical additive corrections from sampled evaluation lifetimes."""

import os
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[key] = "1"
import ctypes as ct
import json
from pathlib import Path
import re
import subprocess
import time

import numpy as np

from model import HERE, OUT, ENGINE, H, SHAPE, SIZE, original
from collect import TYPE, fields, groups, file_hash

KNOTS = np.array([0,4,8,16,24,32,48,64,80,96,112,127])
K = len(KNOTS)-1
P = np.stack([np.interp(np.arange(128),KNOTS,y) for y in np.eye(K+1)[1:]],axis=1)
GRAM = OUT / ("gram.dll" if os.name=="nt" else "gram.so")
PLAYERS = HERE / "players"
FAMILIES = "UWRPDA"
RIDGE = (500,5000,50000)


def build():
    OUT.mkdir(exist_ok=True)
    subprocess.run([os.getenv("CC","gcc"),"-O3","-std=c11","-march=native","-Wall","-Wextra",
                    "-shared","-fPIC", HERE/"gram.c","-o",GRAM],check=True)


def load(split):
    path = OUT / f"{split}.dat"
    doc = json.loads((HERE/"data"/f"{split}-labels.json").read_text())
    assert file_hash(path)==doc["sha256"]
    return np.memmap(path,dtype=TYPE,mode="r",shape=(doc["records"],))


def reduce_by(group, terms):
    return np.bincount(group,terms,minlength=8)


def shuffle(x):
    """Permute the range indicator within each writer role of each root."""
    index = x["id"].astype(int)*2+x["writerQ"]
    order = np.argsort(index, kind="stable")
    tags = index[order]
    starts = np.r_[0,1+np.flatnonzero(tags[1:]!=tags[:-1]),len(tags)]
    rng = np.random.default_rng(2026122705)
    mask = x["rangeQ"]<=24
    result = mask.copy()
    for i,j in zip(starts,starts[1:]):
        rows = order[i:j]
        result[rows] = rng.permutation(mask[rows])
    assert np.array_equal(np.bincount(index,mask),np.bincount(index,result))
    return result


def weight(x, family):
    w = 1/(1+(x["h"].astype(float)/300)**2)
    if family not in ("C","U"):
        if family == "W":
            high = x["gapQ"]<=24
        elif family == "P":
            high = shuffle(x)
        else:
            high = x["rangeQ"]<=24
        w *= 1 + 15*high
    return w / w.mean()


def target(x, family):
    d = x["s"].astype(float) - x["h"]
    if family=="A":
        d = (d - x["sflip"] + x["hflip"])/2
    return d.clip(-128,128)


class Rows:
    def __init__(self, data):
        x = fields(data)
        self.n = len(data)
        self.id = np.ascontiguousarray(x["id"],dtype="<i2")
        assert np.all(self.id[1:]>=self.id[:-1])
        self.sign = (1-2*x["side"]).astype(np.int8)
        self.bucket = groups(x).astype(np.uint8)
        self.ptr = np.empty(self.n+1,dtype="<u4")
        self.pred = np.empty(self.n)
        self.codes = np.empty(np.count_nonzero(data["q"]),dtype="<u2")
        lib = ct.CDLL(str(GRAM))
        void, integer = ct.c_void_p, ct.c_int
        lib.compress_rows.argtypes = [integer, void, integer, void, void, ct.c_uint32]
        lib.compress_rows.restype = ct.c_uint32
        q = data["q"]
        assert q.strides[1] == 1 and 0 < q.strides[0] < 2**31 and self.n < 2**31
        assert self.codes.size < 2**32-1 and self.bucket.max() < 8
        k = lib.compress_rows(self.n,q.ctypes.data,q.strides[0],self.ptr.ctypes.data,
                              self.codes.ctypes.data,self.codes.size)
        assert k == self.codes.size and k == self.ptr[-1]
        lib.multiply.argtypes = [integer]+[void]*7+[ct.c_double,integer]+[void]*3
        lib.multiply.restype = None
        self.multiply = lib.multiply
        self.args = [self.n]+[a.ctypes.data for a in (self.ptr,self.codes,self.bucket,self.sign,self.id)]

    def dot(self, w, y, rho, mode, table=None):
        assert w.shape==y.shape==(self.n,) and w.dtype==y.dtype==float
        assert w.flags.c_contiguous and y.flags.c_contiguous and mode in range(4)
        out = np.zeros(SIZE+8)
        if mode in (0,3):
            assert table.shape==(SIZE+8,) and table.dtype==float and table.flags.c_contiguous
        self.multiply(*self.args,w.ctypes.data,y.ctypes.data,rho,mode,
                      None if table is None else table.ctypes.data, out.ctypes.data,self.pred.ctypes.data)
        return out if mode!=3 else self.pred.copy()


class System:
    def __init__(self, rows, x, family):
        self.rows = rows
        self.w = weight(x,family)
        self.y = target(x,family)
        self.rho = .9 if family=="D" else 0.
        self.anti = family=="A"
        self.width = H if self.anti else 2*H
        self.n = self.width*K
        self.reg = np.r_[np.full(8,1/16.),np.ones(self.n),np.full(8*self.n,4.)]
        self.rhs = self.collapse(rows.dot(self.w,self.y,self.rho,1))
        self.diag = self.collapse(rows.dot(self.w,self.y,self.rho,2),diagonal=True)

    def expand(self, theta):
        terms = (theta[8:].reshape(9,self.width,K))
        curves = (terms[0]+terms[1:]) @ P.T
        if self.anti:
            curves = np.concatenate((curves,-curves),axis=1)
        table = np.empty(SIZE+8)
        table[:8] = 0 if self.anti else theta[:8]
        table[8:] = curves.ravel()
        return table

    def collapse(self, table, diagonal=False):
        vals = table[8:].reshape(8,2*H,128)
        if self.anti:
            vals = vals[:,:H] + (1 if diagonal else -1)*vals[:,H:]
        terms = vals @ (P**2 if diagonal else P)
        return np.r_[np.zeros(8) if self.anti else table[:8],terms.sum(0).ravel(),terms.ravel()]

    def gram(self, theta):
        return self.collapse(self.rows.dot(self.w,self.y,self.rho,0,self.expand(theta)))

    def solve(self, ridge, limit=80, tol=1e-5):
        # Exact diagonal of X'WX in the unconstrained basis, ignoring
        # centering and opposite-view cancellation for preconditioning.
        penalty = ridge*self.reg
        diag = self.diag+penalty
        theta = np.zeros_like(diag)
        r = self.rhs.copy()
        p = r/diag
        initial = prev = r @ p
        if not initial:
            return theta,0,0.
        for it in range(1, limit+1):
            product = self.gram(p)+penalty*p
            dot = p @ product
            assert dot > 0
            t = prev / dot
            theta += t*p
            r -= t*product
            z = r/diag
            err = r @ z
            if err <= tol**2 * initial:
                break
            p = z+(err/prev)*p
            prev = err
        return theta,it,float(np.sqrt(err/initial))


def calibration(x):
    b = groups(x)
    w = weight(x,"U")
    position = (x["h"].astype(float)-x["hflip"])/2-x["material"]
    return b, w, position


def calibrated(table, rows, sets, orig):
    """Project off mean tempo and the old antisymmetric positional slope."""
    b,w,z = sets
    swapped = table.copy()
    swapped[8:] = table[8:].reshape(8,2,H,128)[:,::-1].ravel()
    f = rows.dot(w,w,0,3,table)
    g = rows.dot(w,w,0,3,swapped)
    tempo = reduce_by(b,w*(f+g)*.5)/reduce_by(b,w)
    slope = reduce_by(b,w*z*(f-g)*.5)/reduce_by(b,w*z*z)
    ans = table.copy()
    ans[:8] -= tempo
    old = orig[1].reshape(8,2,H,128)
    odd = (old-old[:,::-1])/32
    ans[8:] -= (slope[:,None,None,None]*odd).ravel()
    return ans, tempo, slope


def control(x, orig):
    b,w,_ = calibration(x)
    z = x["h"].astype(float)-x["material"]
    y = target(x,"C")
    total = reduce_by(b,w)
    mu = reduce_by(b,w*z)/total
    a = reduce_by(b,w*(z-mu[b])*y)/reduce_by(b,w*(z-mu[b])**2)
    slope = a.clip(-.125,.125)
    shift = (reduce_by(b,w*y)/total-mu*slope).clip(-48,48)
    table = np.empty(SIZE+8)
    table[:8] = shift + slope*orig[0]/16
    table[8:] = (orig[1].reshape(8,-1)*slope[:,None]/16).ravel()
    return table, shift, slope


def margins(orig):
    """Per-lane headroom under the fixed 68000 word-sum schedule."""
    table = orig[1]
    lo = np.full((16,H),-32768)
    hi = np.full((16,H),32767)
    group = []
    for line in (ENGINE/"nnue_lanes.h").read_text().splitlines():
        m = re.fullmatch(r"L\(([\d, ]+)\)",line.strip())
        if m:
            group.extend(list(map(int,m[1].split(",")))[1:3])
        if line.startswith("FOLD()"):
            assert group
            a = table[:,group].min(axis=-1)
            z = table[:,group].max(axis=-1)
            lo[:,group] = a - ((32767+a.sum(1))//len(group))[:,None]
            hi[:,group] = z + ((32767-z.sum(1))//len(group))[:,None]
            group = []
    assert not group and (hi[:, :, None]>=table).all() and (lo[:, :, None]<=table).all()
    return lo[...,None],hi[...,None]


def integer(table, orig, allowed, shrink=1.):
    b,t = orig
    lo,hi = allowed
    bias = np.rint(b+shrink*16*table[:8]).astype(np.int64)
    want = np.rint(t+shrink*16*table[8:].reshape(SHAPE)).astype(np.int64)
    got = want.clip(lo,hi)
    assert not np.any(got[:,:,0])
    return (bias,got), int(np.count_nonzero(want!=got))


def loss(x, change, w, rho, d):
    """Within-root signed error with a separately weighted mean-error term."""
    err = (change-d)*(1-2*x["side"])
    root = x["id"]
    mass = np.bincount(root,w)
    sums = np.bincount(root,w*err)
    center = sums/np.where(mass>0,mass,1)
    return float(((w*err**2).sum()-rho*(center*sums).sum())/mass.sum())


def run_one(rows, x, family):
    init = time.monotonic()
    system = System(rows,x,family)
    result = []
    for ridge in RIDGE:
        theta, steps, err = system.solve(ridge)
        result.append((ridge,system.expand(theta),steps,err))
        print(f"{family} lambda={ridge} iterations={steps} relative={err:.3g} "
              f"elapsed={time.monotonic()-init:.1f}s",flush=True)
    return result
