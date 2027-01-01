"""Partial coverage of the first Q writes. Preserve the existing players."""

import argparse
import hashlib
import os
import subprocess
import sys

from decisions import LIVE,HERE,OUT,PLAYS
from probe import ask,read,write,prefix,np
from compile import build

EXE=OUT/("where.exe" if os.name=="nt"else "where")
EVIDENCE=HERE/"dev-where-16384.jsonl.gz"
GATES=("q48","q96","q192","qdelta","qhigh","qlow","qwide")


def run():
    build(EXE)
    cases=read(LIVE/"dev.jsonl.gz")
    ref=read(PLAYS)
    lines="".join(map(prefix,cases))
    data=[dict(id=r["id"])for r in cases]
    print("exe",hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)
    for gate in ("qoff","q65536",*GATES):
        result=ask(gate+":"+str(HERE/"models"/"Guard.bin"),lines,exe=EXE)
        for r,g,v in zip(data,ref,result,strict=True):
            if gate=="qoff":
                assert v[:6]==g["H"][:6]
            if gate=="q65536":
                assert v==g["qwrite:Guard"]
            r[gate]=v
    write(EVIDENCE,data)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--games",nargs="+",choices=GATES)
    a=p.parse_args()
    if a.run:
        if EVIDENCE.exists():
            p.error("Archive already exists")
        run()
    d=read(EVIDENCE)
    for k in d[0]:
        if k=="id":
            continue
        print(k,"mean calls, changed vs H, changed vs full",
              round(np.mean([v[k][4]for v in d]),1),sum(v[k][0]!=v["qoff"][0]for v in d),
              sum(v[k][0]!=v["q65536"][0]for v in d),flush=True)
    for name in a.games or []:
        subprocess.run([sys.executable,"-B",LIVE/"match.py",f"G-{name}","--exe",EXE,
                        "--run","--set","screen","--a",f"{name}:Guard","--cap","16384","-j","1"],
                       check=True)
