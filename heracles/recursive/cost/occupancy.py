"""Descriptive follow-up: how many positive replies occupy a real guest row?"""
from base64 import b64decode
from collections import Counter, defaultdict
import struct

from disks import CAPS, HERE, OUT, digest, load, save, scope


def profile(k):
    f=OUT/(k+".json.gz")
    d=load(f)
    totals={str(c):Counter() for c in CAPS}
    assert len(d["images"])==96
    for j,raw in enumerate(d["images"]):
        c=totals[str(CAPS[j%3])]
        image=b64decode(raw)
        assert len(image)==64*224
        c["snapshots"]+=1
        for offset in range(0,len(image),224):
            v=struct.unpack_from(">64h64B16h",image,offset)
            by_piece=defaultdict(list)
            for value,tag in zip(v[:64],v[64:128],strict=True):
                if value>0:
                    by_piece[tag>>4].append(value)
            for piece,upper in enumerate(v[128:]):
                live=sorted(by_piece[piece],reverse=True)
                assert upper>=max(live,default=0)
                c["positive_bound"]+=upper>0
                c["stale_positive"]+=upper>0 and not live
                if live:
                    c["live"]+=1
                    c["exact"]+=upper==live[0]
                    c["singleton"]+=len(live)==1
                    c["one_or_two"]+=len(live)<=2
                    c["cells"]+=len(live)
                    c["one"]+=live[0]
                    c["two"]+=sum(live[:2])
                    c["sum"]+=sum(live)
    for cap,c in totals.items():
        print(k,cap,dict(c),flush=True)
    return dict(source=digest(f),totals=totals)


if __name__=="__main__":
    scope()
    save(OUT/"occupancy.json",dict(script=digest(HERE/"occupancy.py"),
         arms={k:profile(k) for k in ("bounded-always","bounded-joint")}))
