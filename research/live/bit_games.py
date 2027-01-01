"""Play the declared Q question arms. Check warm carryover before playing."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys

from binary import EXE, HERE, NAMES, PLAYS, read
from match import MATCH, play, player


def verify():
    if not PLAYS.exists():
        raise RuntimeError("Run binary.py --run before the games")
    start=read(MATCH/"screen.jsonl.gz")[0]
    saved=read(MATCH/"A-r8.games.gz")[1]
    with player(EXE,("qfull",16384)) as a, player(EXE,("H",16384)) as b:
        for n,white in enumerate((True,False)):
            actual=play(start["fen"],(a,b),white)
            assert actual==saved["games"][n]
    print("First reversed pair at qfull identical to A-r8 including every call count",
          hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("arms",nargs="+",choices=NAMES[1:])
    a=p.parse_args()
    verify()
    for policy in a.arms:
        subprocess.run([sys.executable,"-B",HERE/"match.py","Q-"+policy,"--run",
                        "--exe",EXE,"--set","screen","--a",policy,
                        "--cap","16384","-j","1"],check=True)
