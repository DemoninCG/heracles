"""Change which information the two-dimensional risk lookup can express."""

import argparse
import hashlib
import subprocess
import sys

from decisions import HOST, HERE, LIVE, PLAYS, read, write, ask, prefix, np
from contact import PLAYERS, saved

ARMS=("base","take","save","sum","pure","half","strong")
PATH=HERE/"dev-risk-16384.jsonl.gz"


def models():
    old=saved()[1].astype(int)
    full=old[24:].reshape(2,10,10)
    zero=full[:,:1,:1]
    take=full[:,:,:1]
    save=full[:,:1,:]
    variants=dict(base=zero,take=take,save=save,sum=take+save-zero,pure=full-zero,
                  half=np.rint(zero+.5*(full-zero)),strong=np.rint(zero+1.5*(full-zero)))
    for name in ARMS:
        t=old.copy()
        if name=="pure":
            t[:24]=0
        t[24:]=np.broadcast_to(variants[name],full.shape).ravel()
        assert np.abs(t).max()<32768
        blob=t.astype("<i2").tobytes()
        dest=PLAYERS/f"R{name}.bin"
        if dest.exists():
            assert dest.read_bytes()==blob
        else:
            with dest.open("xb")as f:
                f.write(blob)
        yield name,dest


def run():
    all0=read(PLAYS)
    cases=read(LIVE/"dev.jsonl.gz")
    text="".join(map(prefix,cases))
    results=[dict(id=r["id"],H=r["H"])for r in all0]
    for k,dest in [("full",PLAYERS/"Risk.bin"),*models()]:
        print(k,hashlib.sha256(dest.read_bytes()).hexdigest(),flush=True)
        outcome=ask("every:"+str(dest),text,exe=HOST)
        for r,z,s in zip(results,outcome,all0,strict=True):
            if k=="full":
                assert z==s["every:Risk"]
            r[k]=z
    write(PATH,results)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--games",nargs="+",choices=ARMS)
    a=p.parse_args()
    if a.run:
        if PATH.exists():
            p.error("Results exist")
        run()
    d=read(PATH)
    for k in ARMS:
        print(k,"changed vs H and full",*(sum(r[k][0]!=r[base][0]for r in d)for base in ("H","full")))
    for k in a.games or []:
        subprocess.run([sys.executable,"-B",LIVE/"match.py","R-"+k,"--run","--exe",HOST,
                        "--set","screen","--cap","16384","--a","every:R"+k,"-j","1"],check=True)
