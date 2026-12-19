#!/usr/bin/env python3
"""Build D28-Q and verify its boot tables and linked kernel in a fresh root."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from replicate import PILOT, digest, replicate


def rebuild(dst):
    replicate(dst,False)
    lab = dst/"heracles/discovery"
    out = lab/"pilot"
    # Use the actual D16 measurements as the comparison, never the
    # timestamped disk as a build input. Reconstruct the prompts offline.
    for f in ("owner.json","edges.md","combined-result.json","combined-jit.json",
              "combined-interp.json","combined-transfer.json"):
        shutil.copyfile(PILOT/f,out/f)
    old,new = PILOT/"edges",out/"edges"
    new.mkdir()
    for f in ("traffic.json","ordinary.gz","late.gz","transfer.gz","solve.json","seal.json","cards.md"):
        shutil.copyfile(old/f,new/f)
    shutil.copytree(old/"writers",new/"writers")
    for args in (("edge_build.py","build","Q"),("edge_check.py","Q")):
        subprocess.run([sys.executable,lab/args[0],*args[1:]],cwd=dst,check=True)

    for f,keys in [("Q.json",("application","uci","asm","sources","board","inputs","macro",
                               "picker","partition","make","tables","tt","free","parent","ticks")),
                   ("Q-audit.json",("application","lab","boot","tests","files"))]:
        a,b = (json.loads((p/f).read_text()) for p in (old,new))
        assert all(a[k]==b[k] for k in keys),f
    disk = dst/"heracles/build/push/d28-Q/mac.dsk"
    print("PASS rebuilt D28-Q: application, short bench, boot, linked kernel and both paths")
    print(disk,digest(disk))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path,help="nonexistent directory")
    rebuild(parser.parse_args().destination.resolve())
