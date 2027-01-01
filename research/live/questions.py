"""Test score equivalence with and without selective capture generation."""

import argparse
import json
import os
import subprocess

import numpy as np
import chess

from live_build import OUT,build
from run import HERE, NET, prefix, read, write

EXE=OUT/("questions.exe" if os.name=="nt" else "questions")


def run(split):
    cases=read(HERE/f"{split}.jsonl.gz")
    p=subprocess.run([EXE,NET,"questions"],input="".join(map(prefix,cases)),
                     stdout=subprocess.PIPE,text=True,check=True)
    return [dict(id=c["id"],**json.loads(line))
            for c,line in zip(cases,p.stdout.splitlines(),strict=True)]


def verify(trace):
    stack=[]
    for ply,mv,fen,hm,b,h,s,v in trace:
        if ply:
            x=stack[ply-1].copy()
            x.push_uci(mv)
            assert x.board_fen()==chess.Board(fen).board_fen()
        stack[ply:]=[chess.Board(fen)]
        assert stack[-1].is_valid()


def report(split,rows):
    control=read(HERE/f"{split}-trace-16384.jsonl.gz")
    for r,c in zip(rows,control,strict=True):
        assert r["id"]==c["id"] and r["H"][:4]==c["H"][:4]
        assert len(r["cases"])==min(64,r["eligible"])
    x=np.array([r[:16]for c in rows for r in c["cases"]])
    assert np.array_equal(x[:,6:8],x[:,10:12])
    assert np.array_equal(x[:,12:14],x[:,14:16])
    print(split,"eligible",sum(c["eligible"]for c in rows),"sample",len(x))
    print("root bit differs",sum((x[:,2]>=x[:,1])!=(x[:,3]>=x[:,1])))
    print("H/S threshold differs",sum(x[:,4]!=x[:,6]),
          "one bit/S differs with delta",sum(x[:,8]!=x[:,6]),
          "visited counts differ",sum(x[:,9]!=x[:,7]))
    print("changed from H after using bit",sum(x[:,4]!=x[:,8]),
          "visits H, S, bit, seven, S no delta, bit no delta",x[:,5::2].sum(0))
    refs=[]
    for c in rows:
        for z in c["cases"]:
            if len(z)>16:
                verify(z[16])
                verify(z[17])
                refs.append((c["id"],z[0]))
    print("legal examples",refs)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.run:
        build(EXE)
    for k in ("pilot","dev"):
        path=HERE/f"{k}-questions.jsonl.gz"
        if a.run:
            if path.exists():
                p.error("Questions exist")
            result=run(k)
            report(k,result)
            write(path,result)
        else:
            report(k,read(path))
