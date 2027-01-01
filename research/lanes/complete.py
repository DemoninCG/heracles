"""All 112 hidden sums and 16 output planes, at the existing 68000 width."""

import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
OUT=HERE/"build"
READER=HERE.parent/"readout"
EXE=OUT/("lanes.exe" if os.name=="nt" else "lanes")
sys.path.insert(0,str(READER))
import model
from model import ENGINE, H, SHAPE, SIZE, nnue_lanes


def build():
    OUT.mkdir(parents=True,exist_ok=True)
    code=(ENGINE/"nnue.c").read_text(encoding="utf8")
    needle="#define NNUE_B1_RT(bkt) NNUE_B1[bkt]"
    assert code.count(needle)==1
    (OUT/"network.inc").write_text(code.replace(needle,"#define NNUE_B1_RT(bkt) g_nnue_b1[bkt]"))
    simple=HERE.parent/"simple"
    subprocess.run([os.environ.get("CC","gcc"),"-O3","-std=c11","-march=native","-fwrapv","-Wall",
                    "-Wextra","-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31","-DINSTALL_INPUT",
                    "-I",OUT,"-I",HERE,"-I",simple,"-I",ENGINE,READER/"host.c",simple/"history.c",
                    ENGINE/"board.c",ENGINE/"movegen.c",ENGINE/"tt.c","-o",EXE],check=True)


def original():
    net=nnue_lanes.Network(ENGINE/"nnue_data_v33.h")
    return (*model.original(),(net.b0.copy(),net.w0.copy()))


def read(path):
    t=np.frombuffer(path.read_bytes(),dtype="<i2").astype(np.int64)
    assert len(t)==8+SIZE+H*769
    k=8+SIZE
    return t[:8],t[8:k].reshape(SHAPE),(t[k:k+H],t[k+H:].reshape(12,64,H))


def write(path,values):
    b,t,(bias,w)=values
    model.validated(b,t,(bias,w))
    blob=b"".join(np.asarray(a,dtype="<i2").tobytes()for a in (b,t,bias,w))
    assert len(blob)==631024
    if path.exists():
        assert path.read_bytes()==blob
    else:
        with path.open("xb")as f:
            f.write(blob)
    print(path.name,hashlib.sha256(blob).hexdigest(),flush=True)


def packed_input(bias,w):
    """Mirror the Rice loader's simultaneous lane scatter and sign handling."""
    schedule=(ENGINE/"nnue_lanes.h").read_text()
    lanes=[]
    scale=[]
    for line in schedule.splitlines():
        m=re.fullmatch(r"[LW]\(([\d, ]+)\)",line.strip())
        if m:
            _,i,j,a,b,_=map(int,m[1].split(","))
            lanes.extend([i,j])
            scale.extend([8>>a,8>>b])
    assert sorted(lanes)==list(range(H))
    factor=np.array(scale)
    backward=(np.arange(H)<nnue_lanes.DENSE)&(np.arange(H)%8<4)
    signed=np.where(backward,-factor,factor)
    actual=w[:,:,lanes]*signed
    base=(bias[lanes]-1)*signed-factor*backward
    base[1::2]+=np.where(factor[1::2]==4,2,3)-backward[1::2]
    def combine(a):
        assert np.max(abs(a))<32768
        v=a[...,::2]+(a[...,1::2]<<16)
        return v.astype(">i4").tobytes()
    return combine(base),combine(actual)


def blob(path):
    b,t,(bias,w)=read(path)
    outputs,table,folds=model.packed(b,t,(bias,w))
    _,inputs=packed_input(bias,w)
    data=outputs+bias.astype(">i2").tobytes()+table+inputs
    assert len(data)==631024
    return data,folds


def samples():
    OUT.mkdir(parents=True,exist_ok=True)
    reference=original()
    write(OUT/"identity.net",reference)
    b,t,(bias,w)=reference
    # Deliberately alter hidden sums only, including pawns, pieces and kings.
    # Leave the output table entirely alone.
    rng=np.random.default_rng(17)
    change=rng.integers(-2,3,size=(12,64,14))
    change[[0,6],:8]=0
    change[[0,6],56:]=0
    w[:,:,1::8]+=change
    bias[1::8]+=2
    write(OUT/"test.net",(b,t,(bias,w)))


if __name__=="__main__":
    build()
    samples()
