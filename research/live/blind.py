"""Evaluate controls with no new chess knowledge on the exposed decisions."""

import argparse
from collections import defaultdict
import os
import subprocess
import sys

import numpy as np

from grade import board_after
from live_build import OUT,build
from run import HERE,read,write,execute
from results import fmt,vote

EXE=OUT/("blind.exe" if os.name=="nt" else "blind")
PLAYS=HERE/"dev-blind-16384.jsonl.gz"
REF=HERE/"dev-blind-16384-grades.jsonl.gz"
CASES=HERE/"dev.jsonl.gz"
PREVIOUS=[HERE/f"dev-{k}-16384-grades.jsonl.gz"for k in ("trace","active","audit","roles","cross","binary")]
PREVIOUS += [HERE.parent/k/f"dev-{m}-16384-grades.jsonl.gz"for k,m in
             (("readout","models"),("revisit","contact"),("threshold","bits"))]


def verify(cases,plays):
    base=read(HERE/"dev-trace-16384.jsonl.gz")
    for r,b,c in zip(plays,base,cases,strict=True):
        assert r["id"]==b["id"]==c["id"] and r["H"][:4]==b["H"][:4]
        legal={m.uci()for m in board_after(c["past"]).legal_moves}
        assert len(r)==34
        for k,a in r.items():
            if k=="id":
                continue
            cap=16384
            if k[0]=="b":
                n,s=k[1:].split("_")
                cap+=int(n)*(1-2*int(s))
            assert a[0]in legal and 0<a[3]<=cap


def report(cases,data):
    groups=[r["cluster"] for r in cases]
    scores=[{}for _ in cases]
    for path in [*PREVIOUS,REF]:
        for c,z,s in zip(cases,read(path),scores,strict=True):
            assert c["id"]==z["id"]
            for m,v in z["scores"].items():
                assert s.get(m,v)==v
                s[m]=v
    allmoves={k:[r[k][0] for r in data]for k in data[0]if k!="id"}
    others=[("trace","S"),("trace","twice"),("roles","r4"),("roles","r8")]
    for src,k in others:
        allmoves[k]=[r[k][0]for r in read(HERE/f"dev-{src}-16384.jsonl.gz")]
    for folder,lab,keys in (("readout","models",["raw"]),("revisit","contact",["branch:Guard"]),
                            ("threshold","bits",None)):
        d=read(HERE.parent/folder/f"dev-{lab}-16384.jsonl.gz")
        for k in keys or [n for n in d[0]if n!="id"]:
            allmoves[k]=[r[k][0]for r in d]
    def comparison(a,b):
        changes=np.array([i!=j for i,j in zip(allmoves[a],allmoves[b])])
        cp=np.array([[s[i][k][0]-s[j][k][0]for k in "PRV"]for s,i,j in zip(scores,allmoves[a],allmoves[b])])
        points=np.array([(s[i]["S"][4]-s[j]["S"][4])/20 for s,i,j in zip(scores,allmoves[a],allmoves[b])])
        return np.column_stack((changes,points,100*vote(cp,20)))
    def summarize(label,arr):
        print(f"{label:22} changed {arr[:,0].sum():6.1f} SF {fmt(arr[:,1],groups)} panel {fmt(arr[:,2],groups)}")
    for p in ("n1","n8","n24","b64","b1024","b2048","b4096"):
        z=[comparison(k,"H") for k in allmoves if k.startswith(p+"_")]
        mean=np.mean(z,axis=0)
        summarize(p+" vs H",mean)
        print("  extremes",[(int(i),round(float(mean[i,1]),2))for i in np.argsort(-abs(mean[:,1]))[:5]])
    for name in allmoves:
        if name in data[0]:
            continue
        summarize(name+" vs H",comparison(name,"H"))
        summarize(name+" vs n1",np.mean([comparison(name,f"n1_{i}")for i in range(8)],axis=0))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--grade",action="store_true")
    p.add_argument("-j",type=int,default=1)
    a=p.parse_args()
    cases=read(CASES)
    if a.run:
        if PLAYS.exists():
            p.error("Plays exist")
        build(EXE)
        data=execute(cases,[16384,"blind"],a.j,EXE)
        verify(cases,data)
        write(PLAYS,data)
    data=read(PLAYS)
    verify(cases,data)
    if a.grade:
        subprocess.run([sys.executable,"-B",HERE/"grade.py","dev",PLAYS,"--cache",OUT/"blind-grades",
                        "--reuse",*PREVIOUS,"-j",str(a.j)],check=True)
    if REF.exists():
        report(cases,data)
