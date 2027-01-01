"""Pack branch models for the native board graph reader."""

import argparse
import struct
from pathlib import Path

from contact import HERE, MODELS, PHASE, saved, np
from inject import write


def pack(name,t):
    # A legal position has phase <= 2*(12+8*4)=88 with promotions.
    # The header below handles 0..63 directly; the assembly saturates
    # all larger phase values before lookup.
    data=bytearray(3*2*int(PHASE[min(i,24)]) for i in range(64))
    data.extend(t[:24].astype(">i2").tobytes())
    if name=="Scale":
        return bytes(data)
    assert name in ("Risk","Guard") and len(t) in (224,2160)
    data.extend(t[24:224].astype(">i2").tobytes())
    assert len(data)==512
    # Target offsets: piece type ordered Pawn to King, all 11*11 combinations.
    data.extend(b"".join(struct.pack(">H",484*max(0,(p&7)-1)) for p in range(16)))
    classes=[0,1,2,2,3,4,5]
    prices=[0,1,3,5,9,20]
    masks=[0]+[classes[(m&-m).bit_length()]+5*(m.bit_count()>1) for m in range(1,64)]
    data.extend(masks)
    data.extend(n*11 for n in masks)
    assert len(data)==672
    for side in range(2):
        for typ in range(1,7):
            for a in range(11):
                for d in range(11):
                    gain=0
                    if typ<6 and a:
                        val=prices[classes[typ]]
                        gain=max(0,val-(prices[(a-1)%5+1] if d else 0))
                    offset=gain*(20 if side else 2)
                    idx=224+(typ+side*8)*121+a*11+d
                    signed=int(t[idx]) if name=="Guard" and (a or d) else 0
                    data.extend(struct.pack(">BBh",offset,0,signed))
    assert len(data)==6480
    return bytes(data)


def make(name,capacity=8192,discard=False):
    assert name in ("Guard","Scale","Risk")
    t=saved()[MODELS.index(name)]
    source=f"    .set HAS_GRAPH,{int(name!='Scale')}\n"+(HERE/"guard.S").read_text()
    if discard:
        at="add.w   (%sp)+,%d0"
        assert source.count(at)==1
        source=source.replace(at,"move.w  (%sp)+,%d0")
    return write(name+("Cost" if discard else ""),capacity,source,data=pack(name,t),labels=["counter"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+",choices=("Guard","Scale","Risk"))
    p.add_argument("--capacity",type=int,default=8192)
    p.add_argument("--discard",action="store_true")
    a=p.parse_args()
    for name in a.names:
        make(name,a.capacity,a.discard)
