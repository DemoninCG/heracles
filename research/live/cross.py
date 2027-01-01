"""Compare delayed promotion, calibration and tempo at Q-to-M transitions."""

import argparse
import hashlib
from pathlib import Path
import os
import numpy as np

from live_build import OUT,build
from run import HERE, read, write, execute

EXE = OUT / ("cross.exe" if os.name=="nt" else "cross")
ARCHIVE = HERE/"dev-cross-16384.jsonl.gz"


def check(rows,cases):
    ref=read(HERE/"dev-roles-16384.jsonl.gz")
    for a,b,c in zip(rows,ref,cases,strict=True):
        assert a["id"]==b["id"]==c["id"]
        assert a["H"][:4]==a["xzero"][:4]==b["r0"][:4]
        assert a["xzero"][4]==b["r0"][16]
        for name,v in a.items():
            if name in ("id","H"):
                continue
            price = 0 if name in ("bias","cal","xzero") else 2 if name in ("odd","even") else 1
            assert v[5] == price*v[4]
    print("current vs writer (moves / submissions)",
          sum(a["current"][0]!=b["r4"][0] for a,b in zip(rows,ref)),
          sum(a["current"][:4]!=b["r4"][:4] for a,b in zip(rows,ref)))
    for name in rows[0]:
        if name in ("id","H"):
            continue
        cols=np.array([r[name][4:] for r in rows])
        print(name,"changes / upgrades / queries / aliases / clock / emergency",
              sum(r[name][0]!=r["H"][0]for r in rows),*np.round(cols.mean(0),2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("-j",type=int,default=2)
    args=p.parse_args()
    cases=read(HERE/"dev.jsonl.gz")
    if args.run:
        if ARCHIVE.exists():
            p.error("Archive exists")
        build(EXE)
        print(hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)
        result=execute(cases,[16384,"cross"],args.j,EXE)
        check(result,cases)
        write(ARCHIVE,result)
    else:
        check(read(ARCHIVE),cases)
