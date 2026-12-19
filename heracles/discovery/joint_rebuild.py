#!/usr/bin/env python3
"""Reproduce J from the frozen source set, without touching the original experiment."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from edge_rebuild import PILOT, digest, rebuild


def reproduce(dst):
    rebuild(dst)
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    # The newly built Q record identifies its own HFS image. Only the
    # D28 decision and D31 choice are needed beyond this fresh parent.
    for f in ("joint.md","edges/result.json","lanes/result.json","lanes/nomination.json"):
        (out/f).parent.mkdir(exist_ok=True)
        shutil.copyfile(PILOT/f,out/f)
    for name in ("joint_build.py","joint_check.py"):
        subprocess.run([sys.executable,lab/name,"J"],cwd=dst,check=True)
    for f,skip in [("J.json",{"disk","elf","seconds"}),("J-audit.json",{"seconds","build","files"})]:
        old,new = [json.loads((p/"joint"/f).read_text()) for p in (PILOT,out)]
        assert old.keys()==new.keys()
        for k in old.keys()-skip:
            assert old[k]==new[k],(f,k)
        if "files" in old:
            for k,v in old["files"].items():
                if k not in ("discovery/pilot/edges/Q.json","discovery/pilot/edges/Q-audit.json"):
                    assert new["files"][k]==v,k
    disk = dst/"heracles/build/push/d32-J/mac.dsk"
    print("PASS rebuilt D32-J: host, application, readout proof, boot, update and short checks")
    print(disk,digest(disk))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path,help="new, nonexistent directory")
    reproduce(p.parse_args().destination.resolve())
