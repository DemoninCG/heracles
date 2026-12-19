#!/usr/bin/env python3
"""D49. Repeat the G chain, build one selected disk and compare the guest proofs."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time

from balance_build import DATA, HERE, HOME, PILOT, digest, load, save
import threshold_rebuild


def pins(a):
    files = [Path(__file__),HERE/"threshold_rebuild.py",HERE/"spool_rebuild.py",
             HERE/"joint_rebuild.py",HERE/"edge_rebuild.py",HERE/"replicate.py",
             DATA/"nomination.json",DATA/f"{a}.json",DATA/f"{a}-audit.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def verify(r,a):
    assert r["inputs"]==pins(a) and r["arm"]==a
    b = load(DATA/f"{a}.json")
    audit = load(DATA/f"{a}-audit.json")
    assert r["application"]==b["application"] and r["uci"]==b["uci"]
    assert r["exchange"]==audit["lab"] and r["update"]==audit["physical"]["lab"]
    assert r["free"]==b["free"] and r["size"]==819200 and len(bytes.fromhex(r["disk"]))==32
    assert r["seconds"]>0
    threshold_rebuild.verify(r["G"],"G")


def run(dst,a):
    t = time.monotonic()
    g = threshold_rebuild.run(dst,"G")
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    for f in ("balance.md","bargain/result.json"):
        (out/f).parent.mkdir(exist_ok=True)
        shutil.copyfile(PILOT/f,out/f)
    for step in ("build","check"):
        subprocess.run([sys.executable,lab/f"balance_{step}.py",a],cwd=dst,check=True)
    for suffix in ("","-audit"):
        f = a+suffix+".json"
        old,new = (load(p/f) for p in (DATA,out/"balance"))
        assert old.keys()==new.keys() and old["inputs"].keys()==new["inputs"].keys()
        for k in old.keys()-{"inputs","seconds","disk","elf"}:
            assert old[k]==new[k],(f,k)
        for k in old["inputs"]:
            if not k.startswith(("discovery/pilot/threshold/G","discovery/pilot/balance/"+a)):
                assert old["inputs"][k]==new["inputs"][k],k
    img = dst/f"heracles/build/push/d49-{a}/mac.dsk"
    b = load(out/f"balance/{a}.json")
    r = dict(inputs=pins(a),G=g,arm=a,application=b["application"],uci=b["uci"],
             exchange=new["lab"],update=new["physical"]["lab"],free=b["free"],
             disk=digest(img),size=img.stat().st_size,seconds=round(time.monotonic()-t,3))
    verify(r,a)
    print("PASS D49 production, both labs, linked and guest checks",img,r["disk"],r["seconds"],"s")
    return r


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    a = load(DATA/"nomination.json")["candidate"]
    assert a and (not args.record or not (DATA/"rebuild.json").exists())
    record = run(args.destination.resolve(),a)
    if args.record:
        save(DATA/"rebuild.json",record)
