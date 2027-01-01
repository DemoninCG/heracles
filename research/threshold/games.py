"""Play the named fixed arms of the threshold screen, in order."""

import argparse
import hashlib
import subprocess
import sys

from survey import EXE,MODELS,LIVE,PLAYS

ARMS=("Sone","Fone","Sstate","Istate","Ystate","Fstate","Imove","Ftree","Itree","Stree")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+",choices=ARMS)
    a=p.parse_args()
    assert PLAYS.exists()
    assert hashlib.sha256(EXE.read_bytes()).hexdigest()=="982d3ca44ad6184fb141c36828c2d907d547fe94b406f1a8c4a0eddc0e051d37"
    for name in a.names:
        subprocess.run([sys.executable,"-B",LIVE/"match.py","T-"+name,"--run","--set","screen",
                        "--exe",EXE,"--a","bits:"+name,"--cap","16384","-j","1"],check=True)
