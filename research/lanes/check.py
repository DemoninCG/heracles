"""Verify the live full-network image, both viewpoints and the changed search."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from complete import HERE, OUT, EXE, read, packed_input, model
sys.path.insert(0,str(HERE.parent/"revisit"))
from check_guest import Worker,APPL_ZONE,measure,lab
from run import read as rows,write
import importlib.util


def sha(data):
    return hashlib.sha256(data).hexdigest()


def host_check():
    spec=importlib.util.spec_from_file_location("reference",HERE.parent/"simple/check.py")
    ref=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    ref.ENGINE=EXE
    os.environ["HERACLES_READOUT"]=str(OUT/"identity.net")
    os.environ["EXPECT_IDENTITY"]="1"
    try:
        ref.main()
    finally:
        del os.environ["HERACLES_READOUT"],os.environ["EXPECT_IDENTITY"]


def memory(name,core):
    source=OUT/f"{name}.net"
    folder=OUT/name
    disk=(folder/"guest.dsk").read_bytes()
    meta=json.loads((folder/"guest.json").read_text())
    assert sha(disk)==meta["disk_sha256"] and sha(source.read_bytes())==meta["model"]
    b,t,(bias,w)=read(source)
    b1,lut,_=model.packed(b,t,(bias,w))
    b0,w0=packed_input(bias,w)
    addresses=meta["extra"]
    tables=dict(g_nnue_b0=b0,g_nnue_w0=w0,NNUE_B0=bias.astype(">i2").tobytes(),
                NNUE_B1=b1,g_nnue_b1=b1,g_nnue_lut=lut)
    hashes={}
    fens=[lab.START]+[r["fen"]for r in rows(HERE.parent/"live/pilot.jsonl.gz")]
    env=dict(os.environ,HERACLES_READOUT=str(source))
    text="".join(f"ucinewgame\nposition fen {fen}\neval\n"for fen in fens)+"quit\n"
    out=subprocess.run([EXE],input=text,text=True,capture_output=True,env=env,check=True)
    host=[int(x.split()[1])for x in out.stdout.splitlines()if x.startswith("eval ")]
    with TemporaryDirectory()as temp:
        path=Path(temp)/"machine.dsk"
        path.write_bytes(disk)
        with closing(Worker(str(path),core=core))as mac:
            for k,expected in tables.items():
                a=addresses[k]
                actual=b"".join(mac._peek_bytes(a+i,min(4096,len(expected)-i))
                                for i in range(0,len(expected),4096))
                if actual!=expected:
                    first=next(i for i,(v,z)in enumerate(zip(actual,expected)) if v!=z)
                    raise AssertionError((k,first,actual[first:first+16].hex(),expected[first:first+16].hex()))
                hashes[k]=sha(actual)
            free=mac.long(mac.long(APPL_ZONE)+12)
            for i,(fen,v)in enumerate(zip(fens,host,strict=True)):
                mac.reset_snapshot()
                mac.new_game()
                mac.set_fen(fen)
                actual=mac.eval_pos()
                assert actual==v,(i,fen,actual,v)
            print(name,core,"tables and scores verified",len(fens),"free",free,"ready",mac.ready,flush=True)
            return dict(name=name,core=core,model=meta["model"],disk=meta["disk_sha256"],
                        hashes=hashes,free=free,ready=mac.ready,values=host)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    p.add_argument("--control",action="store_true")
    p.add_argument("--cores",nargs="+",choices=("jit","interp"),default=["jit","interp"])
    p.add_argument("--suite",action="store_true")
    p.add_argument("--save",action="store_true")
    a=p.parse_args()
    if a.control:
        host_check()
    for name in a.names:
        if not name.isalnum():
            p.error("Use an alphanumeric disk name")
        for core in a.cores:
            target=HERE/f"{name}-{core}-{'suite'if a.suite else 'pilot'}.jsonl.gz"
            if a.save and target.exists():
                p.error(f"Archive exists: {target}")
            if not a.suite:
                report=memory(name,core)
            evidence=measure(name,core,"suite" if a.suite else "pilot",True,EXE,OUT/f"{name}.net",OUT)
            if not a.suite:
                evidence[0]["memory"]=report
            if a.save:
                write(target,evidence)
