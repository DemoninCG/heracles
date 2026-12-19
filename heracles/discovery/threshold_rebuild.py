#!/usr/bin/env python3
"""D40. Rebuild the selected application in an empty root, including the old chain."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time

from spool_rebuild import rebuild
from threshold_build import DATA, HERE, HOME, digest, load, save

PILOT = DATA.parent


def pins(a):
    files = [Path(__file__),HERE/"spool_rebuild.py",HERE/"joint_rebuild.py",HERE/"edge_rebuild.py",
             HERE/"replicate.py",DATA/"nomination.json",DATA/"wires.json",DATA/f"{a}.json",
             DATA/f"{a}-trace.json",DATA/f"{a}-audit.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def verify(record,a):
    assert record["inputs"]==pins(a) and record["arm"]==a
    b = load(DATA/f"{a}.json")
    assert record["application"]==b["application"] and record["uci"]==b["uci"]
    assert record["lab"]==load(DATA/f"{a}-audit.json")["physical"]["lab"]
    assert record["free"]==b["free"] and record["size"]==819200
    assert record["seconds"]>0 and len(bytes.fromhex(record["disk"]))==32


def run(dst,a):
    start = time.monotonic()
    rebuild(dst)
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    files = ["threshold.md","parcel/result.json","parcel/B-trace.json","weft/result.json",
             "weft/seal.json","threshold/calls.json","threshold/wires.json"]
    files += [f"bridge/{s}.{ext}" for s in ("ordinary","late","transfer") for ext in ("gz","json")]
    for f in files:
        (out/f).parent.mkdir(exist_ok=True)
        shutil.copyfile(PILOT/f,out/f)
    shutil.copytree(DATA/"writers",out/"threshold/writers")
    for step in ("build","trace","check"):
        subprocess.run([sys.executable,lab/f"threshold_{step}.py",a],cwd=dst,check=True)
    for suffix in ("","-trace","-audit"):
        f = a+suffix+".json"
        old,new = (load(p/f) for p in (DATA,out/"threshold"))
        skip = {"inputs","seconds"}
        if not suffix:
            skip.update(("disk","elf"))
        assert old.keys()==new.keys() and old["inputs"].keys()==new["inputs"].keys()
        for k in old.keys()-skip:
            assert old[k]==new[k],(f,k)
        for k in old["inputs"]:
            if not k.startswith(("discovery/pilot/spool/","discovery/pilot/threshold/"+a)):
                assert old["inputs"][k]==new["inputs"][k],k
    b = load(out/f"threshold/{a}.json")
    image = dst/f"heracles/build/push/d40-{a}/mac.dsk"
    record = dict(inputs=pins(a),arm=a,application=b["application"],uci=b["uci"],
                  lab=new["physical"]["lab"],disk=digest(image),size=image.stat().st_size,
                  free=b["free"],seconds=round(time.monotonic()-start,3))
    verify(record,a)
    print("PASS rebuilt",a,"including logical streams, ABI and diagnostics",image,record["disk"],flush=True)
    return record


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path,help="nonexistent directory")
    parser.add_argument("--record",action="store_true",help="one-time evidence writer")
    args = parser.parse_args()
    candidate = load(DATA/"nomination.json")["candidate"]
    assert candidate and (not args.record or not (DATA/"rebuild.json").exists())
    rec = run(args.destination.resolve(),candidate)
    if args.record:
        save(DATA/"rebuild.json",rec)
