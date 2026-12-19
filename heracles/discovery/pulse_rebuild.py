#!/usr/bin/env python3
"""D63. Rebuild the nominated disk and verify the full chain of fresh records."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

import imprint_rebuild
from handoff import application
from pulse_build import DATA, HERE, HOME, PILOT, digest, load, manifest, save

ORIGINAL = PILOT/"pre-pulse-rebuild.py.txt"


def files(a):
    stems = ("combined","edges/Q","joint/J","spool/build","threshold/G","balance/Y",
             "imprint/P","pulse/"+a)
    for stem in stems:
        yield stem+".json"
        if stem.startswith(("threshold/","pulse/")):
            yield stem+"-trace.json"
        if stem!="combined":
            yield "spool/audit.json" if stem=="spool/build" else stem+"-audit.json"


def pins(a):
    assert digest(ORIGINAL)=="2b594ad3615a0b2657525db5c000d9e50d0a2e2aa10104d368bfa74a96d563ef"
    paths = [Path(__file__),ORIGINAL,PILOT/"pulse-report.md",DATA/"nomination.json",
             HERE/"imprint_rebuild.py",HOME/"trials/handoff.py",*(PILOT/f for f in files(a))]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def verify(r,a):
    assert r["inputs"]==pins(a) and r["arm"]==a
    assert list(r["records"])==list(files(a))
    fresh = {}
    for f,v in r["records"].items():
        # Reconstruct the exact bytes of the new JSON from the archived
        # record, including references to its own freshly timed parents.
        old = load(PILOT/f)
        if "seconds" in old:
            assert v["seconds"]>0
            old["seconds"] = v["seconds"]
        if "disk" in old:
            assert v["size"]==819200 and v["application"]==old["application"]
            assert len(bytes.fromhex(v["disk"]))==32
            old["disk"] = v["disk"]
        for key in ("inputs","files"):
            for path in old.get(key,{}):
                if path in fresh:
                    assert old[key][path]==digest(HOME/path)
                    old[key][path] = fresh[path]
        if f=="joint/J-audit.json":
            assert old["build"]==digest(PILOT/"joint/J.json")
            old["build"] = fresh["discovery/pilot/joint/J.json"]
        raw = (json.dumps(old,indent=2,ensure_ascii=False)+"\n").encode()
        assert sha256(raw).hexdigest()==v["sha"],f
        fresh["discovery/pilot/"+f] = v["sha"]
    if r["seconds"] is None:
        assert a=="D" and r["wrapper"]==digest(ORIGINAL)
        assert fresh["discovery/pilot/pulse/D-audit.json"]=="0a6d8d76410e01f1fe27af88c866d1fe12be1d7df36d522332b903893fb8844b"
    else:
        assert r["seconds"]>0 and r["wrapper"]==digest(Path(__file__))


def finish(dst,a,start):
    home = dst/"heracles"
    out = home/"discovery/pilot"
    records = {}
    for f in files(a):
        path = out/f
        b = load(path)
        v = records[f] = dict(sha=digest(path))
        if "seconds" in b:
            v["seconds"] = b["seconds"]
        if "disk" in b:
            root = home/"build/push"/load(PILOT/f)["name"]
            m = manifest(root)
            img = root/"mac.dsk"
            v.update(application=application(root),size=img.stat().st_size,disk=digest(img))
            assert v["disk"]==m["disk"]==b["disk"] and m["uci"]==b["uci"]
        for k,h in b.get("inputs",{}).items():
            # D28 keyed its six input files by basename.
            if f=="edges/Q.json":
                loc = out.parent if k in ("edge_build.py","edge_boot.h") else (
                    out if k=="edges.md" else out/"edges")
            else:
                loc = home
            assert digest(loc/k)==h,(f,k)
    seconds = None if start is None else round(time.monotonic()-start,3)
    r = dict(inputs=pins(a),wrapper=digest(out.parent/"pulse_rebuild.py"),arm=a,
             records=records,seconds=seconds)
    verify(r,a)
    print("PASS",len(records),"fresh records, D63 production and diagnostics",records[f"pulse/{a}.json"])
    return r


def run(dst,a):
    start = time.monotonic()
    imprint_rebuild.run(dst,"P")
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    for f in ("pulse.md","pulse-asm.md","dial/result.json"):
        (out/f).parent.mkdir(exist_ok=True)
        shutil.copyfile(PILOT/f,out/f)
    for step in ("build","trace","check"):
        subprocess.run([sys.executable,lab/f"pulse_{step}.py",a],cwd=dst,check=True)
    return finish(dst,a,start)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--record",action="store_true")
    parser.add_argument("--finish",action="store_true",help="reconcile the original completed run only")
    args = parser.parse_args()
    from pulse_result import nomination
    n = nomination()
    assert n==load(DATA/"nomination.json") and n["candidate"]
    assert not args.record or not (DATA/"rebuild.json").exists()
    root,a = args.destination.resolve(),n["candidate"]
    record = finish(root,a,None) if args.finish else run(root,a)
    if args.record:
        save(DATA/"rebuild.json",record)
