"""Verify curved LUT construction against exact integers, with no assembler run."""
import argparse
from pathlib import Path
import sys
from inputs import NET, ROOT, settings
sys.path.insert(0,str(ROOT/"heracles/mac"))
import nnue_lanes
import numpy as np


def verify(model):
    settings()
    net=nnue_lanes.Network(model)
    assert net.curves
    # nnue_load.inc CURVE_ROWS. The hinge changes the forward differences
    # when q is 64. The final increment goes to 128 without a lookup.
    d0=np.zeros((16,112),dtype=np.int64)
    d1=2*net.w1+256*net.u1
    d2=4*net.w1
    dmax=[0,0,0]
    signed_min=0
    signed_max=0
    peak=(-1,0,0,0)
    scaled_overflow={264:0,272:0}
    for q in range(128):
        if q==64:
            d1+=2*net.h1
            d2+=4*net.h1
        n=net.w1*q*q+net.u1*(128*q)+net.h1*max(q-64,0)**2
        assert np.array_equal(d0,2*n)
        expected=np.sign(n)*((abs(n)+8192)//16384)
        assert np.all((-32768<=expected)&(expected<=32767))
        head,lane=np.unravel_index(expected.argmax(),expected.shape)
        peak=max(peak,(int(expected[head,lane]),int(head//2),int(head%2*112+lane),q))
        for g in scaled_overflow:
            # Counterexample only: the host does NOT rescale single LUT entries.
            naive=np.sign(expected)*((abs(expected)*g)//256)
            scaled_overflow[g]+=int(((naive<-32768)|(naive>32767)).sum())
        # ADD.L doubles D0 and sets X from its old sign bit. SUBX.L
        # subtracts -32768 and X. Observe the signed high word only.
        packed=2*d0+32768-(d0<0)
        signed_min=min(signed_min,int(packed.min()))
        signed_max=max(signed_max,int(packed.max()))
        hi=((packed&0xffffffff)>>16).astype(np.int16)
        assert np.array_equal(hi,expected)
        assert not expected[:,q<net.first].any()
        d0+=d1
        d1+=d2
        for i,x in enumerate((d0,d1,d2)):
            dmax[i]=max(dmax[i],int(abs(x).max()))
    assert max(dmax)<2**31
    print("LUT entries",128*16*112,"D0/D1/D2 peak magnitude",dmax,
          "4*num + rounding",signed_min,signed_max)
    print("Peak (value,bucket,view*112+lane,q)",peak,
          "outside int16 if scaled entry by entry",scaled_overflow)


if __name__=="__main__":
    assert __debug__
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",type=Path,default=NET)
    verify(parser.parse_args().model)
