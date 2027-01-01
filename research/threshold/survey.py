"""Live answers using training labels or their integer classifiers."""

import argparse
import hashlib
import json
import os
import subprocess
import sys

from learn_bits import MODELS,parameters
from collect_q import LIVE,OUT,HERE,NET,read,write,prefix,np,build
from results import compare
from grade import board_after

EXE=OUT/("compare.exe"if os.name=="nt"else "compare")
OBS=HERE/"dev-oracle-16384.jsonl.gz"
PLAYS=HERE/"dev-bits-16384.jsonl.gz"
GRADES=HERE/"dev-bits-16384-grades.jsonl.gz"
ORACLES=("identity","ghost","raw","S","I","Y","F")


def collect(cases,privileged):
    payload="".join(map(prefix,cases))
    tables={}
    for mode in ORACLES if privileged else [name for name,_ in parameters()]:
        cfg=mode if privileged else "bits:"+str(MODELS/(mode+".bits"))
        proc=subprocess.run([EXE,NET,"16384","bits",cfg],input=payload,stdout=subprocess.PIPE,
                            text=True,check=True)
        col=list(map(json.loads,proc.stdout.splitlines()))
        assert len(col)==len(cases)
        tables["teacher"+mode if privileged else mode]=col
        print(mode,"complete",flush=True)
    return [dict(id=c["id"],**{k:v[i]for k,v in tables.items()})for i,c in enumerate(cases)]


def check(cases,batches):
    base=read(LIVE/"dev-trace-16384.jsonl.gz")
    for i,(row,ref,c) in enumerate(zip(batches,base,cases,strict=True)):
        assert row["id"]==c["id"]==ref["id"]==i
        legal={m.uci() for m in board_after(c["past"]).legal_moves}
        for name,r in row.items():
            if name=="id":
                continue
            assert r[0]in legal and 0<r[3]<=16384 and r[7]+r[8]<=r[4]<=r[3]
            if name in ("teacheridentity","teacherghost"):
                assert r[:4]==ref["H"][:4]
            if not name.startswith("teacher"):
                assert r[5]==r[6]==0
        if "teacherghost" in row:
            assert row["teacherghost"][4]==row["teacheridentity"][4]
    print("changed, visits, teacher requests, extra shadow calls, vetoes, grants")
    for name in batches[0]:
        if name=="id":
            continue
        print(name,sum(a[name][0]!=b["H"][0]for a,b in zip(batches,base)),
              *np.round(np.array([r[name][4:]for r in batches]).mean(0),2))


def grade(oracle,other,jobs):
    temp=OUT/"dev-combined.jsonl.gz"
    merged=[a|b for a,b in zip(oracle,other,strict=True)]
    if temp.exists():
        assert read(temp)==merged
    else:
        write(temp,merged)
    old=[LIVE/f"dev-{name}-16384-grades.jsonl.gz" for name in ("trace","audit","active","roles","cross","binary")]
    old.extend([HERE.parent/"readout/dev-models-16384-grades.jsonl.gz",
                HERE.parent/"revisit/dev-contact-16384-grades.jsonl.gz"])
    subprocess.run([sys.executable,"-B",LIVE/"grade.py","dev",temp,"--out",GRADES,
                    "--cache",OUT/"grades","--reuse",*old,"-j",str(jobs)],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--teachers",action="store_true")
    p.add_argument("--models",action="store_true")
    p.add_argument("--grade",action="store_true")
    p.add_argument("-j",type=int,default=1)
    a=p.parse_args()
    if a.build:
        OUT.mkdir(exist_ok=True)
        build(EXE)
        print("SHA256",hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)
    cases=read(LIVE/"dev.jsonl.gz")
    for path,flag in ((OBS,a.teachers),(PLAYS,a.models)):
        if flag:
            if path.exists():
                p.error("Archive exists")
            results=collect(cases,path==OBS)
            check(cases,results)
            write(path,results)
        elif path.exists():
            check(cases,read(path))
    if a.grade:
        grade(read(OBS),read(PLAYS),a.j)
    if GRADES.exists():
        choices=[read(OBS),read(PLAYS)]
        contrasts=[(name,"teacheridentity") for table in choices for name in table[0]
                   if name not in ("id","teacheridentity","teacherghost")]
        compare(cases,choices,[read(GRADES)],contrasts)
