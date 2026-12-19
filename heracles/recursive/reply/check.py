"""Run all locked check steps serially inside one thermal scope."""
import subprocess as sp
import sys

from base import OUT, ROOT, digest, load


def run(script,*args):
    sp.run([sys.executable,"-B",script,*args],cwd=ROOT,check=True)


if __name__=="__main__":
    assert digest(OUT/"build.json")=="cc78f53a18c1bf2ed411c6b589227c5f041212b00e4df6a724ce06850cb46122"
    assert digest(OUT/"programs.json")==load(OUT/"build.json")["inputs"]["programs.json"]
    run("collect.py","check")
    run("synthesize.py","check")
    run("compile_reply.py","check")
    run("deploy.py","run","audit")
    run("exposure.py")
