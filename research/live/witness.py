"""One-occurrence replays of two revealed failures of the one-bit test."""

import argparse
import json
import os
import subprocess

import chess

from live_build import OUT,build
from run import NET, HERE, read, write, prefix
from grade import board_after

EXE=OUT/("witness.exe" if os.name=="nt" else "witness")
FILE=HERE/"witness.jsonl.gz"


def run(cases):
    choices=[(63,2894,[-31000,34,35,0]),(198,532,[-31000,-33,-34,0])]
    tasks=[(i,node,d)for i,node,edits in choices for d in edits]
    text="".join(f"{j} {d}\t{prefix(cases[i])}"for i,j,d in tasks)
    proc=subprocess.run([EXE,NET,"witness"],input=text,text=True,stdout=subprocess.PIPE,check=True)
    return [dict(id=i,node=j,**json.loads(line))for (i,j,d),line in zip(tasks,proc.stdout.splitlines(),strict=True)]


def report(cases,rows):
    controls=read(HERE/"dev-trace-16384.jsonl.gz")
    for r in rows:
        i=r["id"]
        b=board_after(cases[i]["past"])
        moves=[a[4]for a in r["path"]if a[4]]
        if r["change"]==-31000:
            print(i,b.fen(),b.variation_san([chess.Move.from_uci(m) for m in moves]))
            assert r["result"][:4]==controls[i]["H"][:4]
        for m in moves:
            b.push_uci(m)
        assert b.fen().split()[:2]==r["fen"].split()[:2] and b.halfmove_clock==r["clock"]
        capture=list(b.generate_legal_captures())
        assert len(capture)==1
        print("H" if r["change"]==-31000 else "S" if not r["change"] else r["change"],
              "child",b.san(capture[0]),"subtree",r["subtree"],"local",r["v"],"final",r["result"][:4])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    cases=read(HERE/"dev.jsonl.gz")
    if a.run:
        if FILE.exists():
            p.error("Archive exists")
        build(EXE)
        data=run(cases)
        report(cases,data)
        write(FILE,data)
    else:
        report(cases,read(FILE))
