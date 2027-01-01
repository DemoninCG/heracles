"""Run one or more prespecified model-by-site blocks, one worker."""

import argparse
import subprocess
import sys

from decisions import HOST, PLAYS, LIVE, saved


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sites",nargs="+",choices=("branch","promo","qwrite","every"))
    p.add_argument("--models",nargs="+",default=["Guard","Scale","Edges","Risk"],
                   choices=("Scale","Risk","Guard","Edges"))
    a=p.parse_args()
    saved()
    if not PLAYS.exists():
        p.error("Run decisions.py first")
    for site in a.sites:
        for name in a.models:
            subprocess.run([sys.executable,"-B",LIVE/"match.py",f"G-{site}-{name}",
                            "--exe",HOST,"--run","--set","screen","--a",f"{site}:{name}",
                            "--cap","16384","-j","1"],check=True)
