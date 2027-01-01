"""Install a compiled cutoff decision at the narrow Q comparison on the Plus."""

import argparse
import os
import struct
import sys

from learn_bits import HERE,OUT,MODELS,unpack,np,write
from collect_q import build
sys.path.insert(0,str(HERE.parent/"revisit"))
import inject
from check_guest import measure

HOST=OUT/("qhost.exe"if os.name=="nt"else "qhost")
CAPACITY=29696


def install(name):
    data=b""
    mode=-1
    constant=0
    if name!="tag":
        kind,t=unpack((MODELS/f"{name}.bits").read_bytes())
        mode=("one","state","move").index(kind)
        if mode:
            # Byte offsets include the phase-offset table itself.
            data=b"".join(struct.pack(">H",192+512*((j>=10)+(j>=13)+(j>=19)))for j in range(96))
            data+=t.astype(">i2").tobytes()
        else:
            constant=int(t[0])
    source=f"    .set MODE,{mode}\n    .set THRESHOLD,{constant}\n"+(HERE/"compare.S").read_text()
    return inject.write("cut"+name,CAPACITY,source,data,["counter"],site="q")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    p.add_argument("--build",action="store_true")
    p.add_argument("--measure",choices=("pilot","suite"))
    p.add_argument("--cores",nargs="+",choices=("jit","interp"),default=["jit"])
    p.add_argument("--save",action="store_true")
    a=p.parse_args()
    if a.build:
        build(HOST)
    for name in a.names:
        if not name.isalnum():
            p.error("Use model names")
        info=install(name)
        if a.measure:
            config="qtag"if name=="tag"else "bits:"+str(MODELS/f"{name}.bits")
            for core in a.cores:
                dest=HERE/f"{name}-{core}-{a.measure}.jsonl.gz"
                if a.save and dest.exists():
                    p.error(f"Archive exists: {dest}")
                evidence=measure("cut"+name,core,a.measure,exe=HOST,config=config)
                if a.save:
                    write(dest,evidence)
