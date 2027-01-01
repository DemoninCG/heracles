"""Frozen readout-and-input network games. Use the generic paired recorder."""

import argparse
import hashlib
import subprocess
import sys

from rescore import HERE,OUT,START,complete,restore,load,read

LIVE=HERE.parent/"live"
MATCH=LIVE/"matches"


def run(name,config,options):
    subprocess.run([sys.executable,"-B",LIVE/"match.py",name,"--exe",complete.EXE,
                    "--run","--a","net:"+config,"--cap","16384","-j","1",*options],check=True)


def verify():
    disk=OUT/"identity.net"
    if not disk.exists():
        disk.write_bytes(START.read_bytes())
    assert disk.read_bytes()==START.read_bytes()
    name="M-smoke"
    archive=MATCH/(name+".games.gz")
    if not archive.exists():
        run(name,"identity",["--set","smoke","--n","3"])
    header,*rows=read(archive)
    assert header["exe_sha"]==hashlib.sha256(complete.EXE.read_bytes()).hexdigest()
    assert header["models"]["net:identity"]==hashlib.sha256(disk.read_bytes()).hexdigest()
    assert len(rows)==3
    assert all(row["games"][0][2]==row["games"][1][2]for row in rows)
    print("Identity: all",sum(len(r["games"][0][2])for r in rows),"turns repeat exactly",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="*")
    p.add_argument("--tag",default="static")
    a=p.parse_args()
    selected=load(a.tag+"-measure")[1]["names"][1:]
    assert set(a.names)<=set(selected)
    verify()
    for name in a.names:
        restore(name)
        run("M-"+name,name,["--set","screen"])
