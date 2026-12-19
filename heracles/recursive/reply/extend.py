"""R11 and R12: one serial worker for collection and scoring."""
from pathlib import Path
import subprocess as sp
import sys


def run(script,*args):
    sp.run([sys.executable,"-B",script,*args],cwd=Path(__file__).resolve().parent,check=True)


if __name__=="__main__":
    run("details.py","profile")
    run("follow.py")
    run("details.py")
    run("effect.py")
    run("lower.py")
