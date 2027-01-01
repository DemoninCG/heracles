"""Check Q policy identity and measure threshold and margin effects."""

import argparse
import hashlib
import os
import subprocess
import sys

import numpy as np

from live_build import OUT,build
from run import HERE, read, write, execute
from results import compare

EXE=OUT/("binary.exe" if os.name=="nt" else "binary")
PLAYS=HERE/"dev-binary-16384.jsonl.gz"
SCORES=HERE/"dev-binary-16384-grades.jsonl.gz"
NAMES=("qfull","qbits","qthin","qveto","qgrant","qopen","qsmall","qmargin")


def check(rows):
    old=read(HERE/"dev-roles-16384.jsonl.gz")
    for r,b in zip(rows,old,strict=True):
        assert r["id"]==b["id"] and r["H"][:4]==b["r0"][:4]
        assert r["qfull"][:4]==b["r8"][:4] and r["qfull"][5]==b["r8"][5]
        for name in NAMES:
            m,s,d,n,prepared,paid,narrow,wide,queries,veto,grant,changes=r[name]
            assert 0<=paid<=min(queries,prepared) and 0<=changes<=queries<=narrow+wide
            assert 0<=veto+grant<=narrow
            if name in ("qveto","qgrant","qthin"):
                assert changes==veto+grant
            if name=="qveto":
                assert not grant
            if name=="qgrant":
                assert not veto
            if name=="qopen":
                assert not veto and not grant and queries<=wide
    print("changes, prepared paid, narrow open, qualified reads, veto grant changed scores")
    for k in NAMES:
        print(k,sum(r[k][0]!=r["H"][0] for r in rows),
              *np.round(np.array([r[k][4:] for r in rows]).mean(0),2))


def grade(workers):
    prior=[HERE/f"dev-{mode}-16384-grades.jsonl.gz" for mode in ("trace","active","roles","audit","cross")]
    prior.append(HERE.parent/"readout/dev-models-16384-grades.jsonl.gz")
    subprocess.run([sys.executable,"-B",HERE/"grade.py","dev",PLAYS,"--cache",OUT/"binary-grades",
                    "--reuse",*prior,"-j",str(workers)],check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--grade",action="store_true")
    p.add_argument("-j",type=int,default=1)
    a=p.parse_args()
    cases=read(HERE/"dev.jsonl.gz")
    if a.run:
        if PLAYS.exists():
            p.error("Plays already collected")
        build(EXE)
        print("SHA-256",hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)
        rows=execute(cases,[16384,"binary"],a.j,EXE)
        check(rows)
        write(PLAYS,rows)
    else:
        rows=read(PLAYS)
        check(rows)
    if a.grade:
        grade(a.j)
    if SCORES.exists():
        contrasts=[(k,"H")for k in NAMES]
        contrasts += [("qbits","qfull"),("qbits","qthin"),("qbits","qopen"),
                      ("qthin","qmargin"),("qveto","qgrant"),("qsmall","qfull")]
        compare(cases,[rows],[read(SCORES)],contrasts)


if __name__=="__main__":
    main()
