#!/usr/bin/env python3
"""D56. Reconstruct the nominated disk from the repaired sources in a new root."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time

import balance_rebuild
from imprint_build import DATA, HERE, HOME, PILOT, digest, load, save


def pins(a):
    files = [Path(__file__),HERE/"balance_rebuild.py",HERE/"imprint_build.py",HERE/"imprint_check.py",
             DATA/"nomination.json",DATA/f"{a}.json",DATA/f"{a}-audit.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def verify(r,a):
    assert r["inputs"]==pins(a) and r["arm"]==a
    b = load(DATA/f"{a}.json")
    check = load(DATA/f"{a}-audit.json")
    assert r["application"]==b["application"] and r["uci"]==b["uci"]
    assert r["writer"]==check["lab"] and r["update"]==check["physical"]["lab"]
    assert r["tables"]==check["physical"]["tables"]
    assert r["free"]==b["free"] and r["size"]==819200 and len(bytes.fromhex(r["disk"]))==32
    assert r["seconds"]>0
    balance_rebuild.verify(r["Y"],"Y")


def run(dst,a):
    t = time.monotonic()
    y = balance_rebuild.run(dst,"Y")
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    for f in ("imprint.md","imprint-reader.md","pre-imprint-reader.diff","stamp/result.json"):
        (out/f).parent.mkdir(exist_ok=True)
        shutil.copyfile(PILOT/f,out/f)
    for step in ("build","check"):
        subprocess.run([sys.executable,lab/f"imprint_{step}.py",a],cwd=dst,check=True)
    for suffix in ("","-audit"):
        f = a+suffix+".json"
        old,new = (load(p/f) for p in (DATA,out/"imprint"))
        assert old.keys()==new.keys() and old["inputs"].keys()==new["inputs"].keys()
        for k in old.keys()-{"inputs","seconds","disk","elf"}:
            assert old[k]==new[k],(f,k)
        for k in old["inputs"]:
            if not k.startswith(("discovery/pilot/threshold/G","discovery/pilot/balance/Y",
                                 "discovery/pilot/imprint/"+a)):
                assert old["inputs"][k]==new["inputs"][k],k
    img = dst/f"heracles/build/push/d56-{a}/mac.dsk"
    b = load(out/f"imprint/{a}.json")
    r = dict(inputs=pins(a),Y=y,arm=a,application=b["application"],uci=b["uci"],
             writer=new["lab"],update=new["physical"]["lab"],tables=new["physical"]["tables"],
             free=b["free"],disk=digest(img),size=img.stat().st_size,seconds=round(time.monotonic()-t,3))
    verify(r,a)
    print("PASS D56 production, labs, linked and dense checks",img,r["disk"],r["seconds"],"s")
    return r


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    from imprint_result import nomination
    n = nomination()
    assert n==load(DATA/"nomination.json") and n["candidate"]
    assert not args.record or not (DATA/"rebuild.json").exists()
    record = run(args.destination.resolve(),n["candidate"])
    if args.record:
        save(DATA/"rebuild.json",record)
