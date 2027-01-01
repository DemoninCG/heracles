"""Run selected fixed members of the prespecified readout screen serially."""

import argparse
import hashlib
import subprocess
import sys

from assess import NAMES, EXE, restore, LIVE, read


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("arms",nargs="+",choices=NAMES[1:])
    a=p.parse_args()
    sha=hashlib.sha256(EXE.read_bytes()).hexdigest()
    assert sha=="328d97904f7d0bec29aed5ca661bd0c27346c5d45135fccaa0af21a27afc011a"
    header,*cases=read(LIVE/"matches/readout-smoke.games.gz")
    assert len(cases)==3 and header["exe_sha"]==sha
    assert all(r["games"][0][2]==r["games"][1][2]for r in cases)
    for name in a.arms:
        restore(name)
        subprocess.run([sys.executable,"-B",LIVE/"match.py","L-"+name,"--run",
                        "--exe",EXE,"--set","screen","--a","lut:"+name,
                        "--cap","16384","-j","1"],check=True)
