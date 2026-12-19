"""R17. The previous inventory is read-only, including the instrumented engine."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
STATE=HERE.parent/"state"
OLD=STATE/"evidence"
OUT=HERE/"evidence"
sys.path.insert(0,str(STATE))
from inputs import SOURCE, c_of, digest, edit, jobs, lab, load, save, scope

WORK=lab.WORK/"depth"
PLAN="21c25d4a926fdb9b06e8165842267d8afcdf5faea9a367a3a0827b5a6218808e"
SEAL="87fe59373fb2dab6254162ba47438f467ebd838d81739974677e51c0e4a6abaa"


def pins():
    scope()
    lab.pins()
    assert digest(HERE/"R17.md")==PLAN
    assert digest(STATE/"SHA256SUMS")==SEAL
    for line in (STATE/"SHA256SUMS").read_text().splitlines():
        h,f=line.split("  ",1)
        assert digest(STATE/f)==h,f
    OUT.mkdir(exist_ok=True)
    WORK.mkdir(parents=True,exist_ok=True)
    return {p.name:digest(p) for p in (HERE/"depth_io.py",HERE/"R17.md",STATE/"SHA256SUMS")}


def seed(i,leg):
    return (i*2+leg+1)<<20


def mix(x):
    x=((x^(x>>16))*0x7feb352d)&0xffffffff
    x=((x^(x>>15))*0x846ca68b)&0xffffffff
    return x^(x>>16)


def reduction(h,r,cap,c):
    return min(cap,max(0,r-((h+4*c)>>11)))
