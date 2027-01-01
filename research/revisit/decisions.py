"""Test whether contact corrections affect the actual submission."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from contact import MODELS, PLAYERS, saved
from compile import HERE, LIVE, OUT, build
from probe import ask, read, write, prefix, np
from grade import board_after
from results import compare

HOST=OUT/("contacts.exe" if os.name=="nt" else "contacts")
PLAYS=HERE/"dev-contact-16384.jsonl.gz"
REF=HERE/"dev-contact-16384-grades.jsonl.gz"


def run(cases):
    models=saved()
    text="".join(prefix(r)for r in cases)
    data={}
    control=read(HERE/"dev-requests-16384.jsonl.gz")
    for cfg in ("H","tag","plus32"):
        batch=ask(cfg,text,exe=HOST)
        assert all(r[cfg]==v for r,v in zip(control,batch,strict=True))
        data[cfg]=batch
    for name,t in zip(MODELS,models,strict=True):
        path=PLAYERS/(name+".bin")
        for mode in ("branch","promo","qwrite","every"):
            if mode!="branch" and name not in ("Scale","Risk","Guard","Edges"):
                continue
            cfg=mode+":"+name
            batch=ask(mode+":"+str(path),text,exe=HOST)
            if mode=="branch":
                assert all(v[4]==v[6]for v in batch)
            if mode=="promo":
                assert all(v[4]==v[11]for v in batch)
            data[cfg]=batch
            print("searched",cfg,"calls",round(np.mean([r[4]for r in batch]),1),flush=True)
    return [dict(id=c["id"],**{k:v[i]for k,v in data.items()})for i,c in enumerate(cases)]


def check(cases,rows):
    control=read(HERE/"dev-requests-16384.jsonl.gz")
    for c,row,old in zip(cases,rows,control,strict=True):
        assert c["id"]==row["id"]==old["id"]
        assert row["H"]==old["H"]==row["tag"][:6]+[0]*6
        legal={m.uci()for m in board_after(c["past"]).legal_moves}
        for k,r in row.items():
            if k=="id":
                continue
            assert r[0] in legal and 0<r[3]<=16384 and r[3]==r[5]


def judge(workers):
    prev=[LIVE/f"dev-{k}-16384-grades.jsonl.gz"for k in ("trace","active","roles","audit","cross")]
    prev.append(HERE.parent/"readout/dev-models-16384-grades.jsonl.gz")
    subprocess.run([sys.executable,"-B",LIVE/"grade.py","dev",PLAYS,"--out",REF,
                    "--reuse",*prev,"--cache",OUT/"grades","-j",str(workers)],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--grade",action="store_true")
    p.add_argument("-j",type=int,default=1)
    args=p.parse_args()
    cases=read(LIVE/"dev.jsonl.gz")
    if args.run:
        if PLAYS.exists():
            p.error("Decisions exist")
        build(HOST)
        print(hashlib.sha256(HOST.read_bytes()).hexdigest(),flush=True)
        data=run(cases)
        check(cases,data)
        write(PLAYS,data)
    rows=read(PLAYS)
    check(cases,rows)
    if args.grade:
        judge(args.j)
    if REF.exists():
        names=[k for k in rows[0] if ":" in k]
        contrasts=[(name,"H")for name in names]+[(name,name.split(":")[0]+":Scale")for name in names
                                                  if name.endswith(":Edges")]
        compare(cases,[rows],[read(REF)],contrasts)
