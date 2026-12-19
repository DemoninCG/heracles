#!/usr/bin/env python3
"""Rebuild D37 from the frozen J recipe and D36 offset list; no new requests."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from joint_rebuild import PILOT, digest, reproduce


def rebuild(dst):
    reproduce(dst)
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    for f in ("spool.md","spool-reader.md","pre-spool-reader.diff","loom/result.json"):
        (out/f).parent.mkdir(exist_ok=True)
        shutil.copyfile(PILOT/f,out/f)
    for f in ("spool_build.py","spool_check.py"):
        subprocess.run([sys.executable,lab/f],cwd=dst,check=True)
    for f,skip in [("build.json",{"disk","elf","seconds"}),("audit.json",{"seconds"})]:
        a,b = [json.loads((p/"spool"/f).read_text()) for p in (PILOT,out)]
        assert a.keys()==b.keys()
        for k in a.keys()-skip-{"inputs"}:
            assert a[k]==b[k],(f,k)
        assert a["inputs"].keys()==b["inputs"].keys()
        for k,v in a["inputs"].items():
            if k not in ("discovery/pilot/joint/J.json","discovery/pilot/joint/J-audit.json",
                         "discovery/pilot/spool/build.json"):
                assert b["inputs"][k]==v,k
    disk = dst/"heracles/build/push/d37-P/mac.dsk"
    print("PASS rebuilt d37-P: host, application, linked checks, reserved bytes, updates, short tests")
    print(disk,digest(disk))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path,help="new, nonexistent directory")
    rebuild(p.parse_args().destination.resolve())
