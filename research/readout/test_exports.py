"""Install learned values into an identity-tested disk layout and check play."""

import argparse
from pathlib import Path
import hashlib
import json
import subprocess
import sys

from model import HERE, OUT, read, packed
from train import restore


def sha(data):
    return hashlib.sha256(data).hexdigest()


def install(name):
    path=restore(name)
    base=OUT/"original"
    disk=bytearray((base/"guest.dsk").read_bytes())
    meta=json.loads((base/"guest.json").read_text())
    assert meta["disk_sha256"]==sha(disk)
    bias,table,_=packed(*read(OUT/"original.lut"))
    at=meta["table_start"]
    end=meta["used_bytes"]
    assert disk[at:end]==bias+table
    bias,table,folds=packed(*read(path))
    disk[at:end]=bias+table
    assert len(disk)==819200
    meta.update(disk_sha256=sha(disk),model=sha(path.read_bytes()),folds=folds)
    target=OUT/name
    target.mkdir(exist_ok=True)
    (target/"guest.dsk").write_bytes(disk)
    (target/"guest.json").write_text(json.dumps(meta,indent=2)+"\n")
    print(name,meta["disk_sha256"],flush=True)
    return path


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    p.add_argument("--pilot",action="store_true")
    p.add_argument("--suite",action="store_true")
    args=p.parse_args()
    for name in args.names:
        if not name.isalnum() or name=="original":
            p.error("Expected learned model name")
        path=install(name)
        if args.pilot:
            subprocess.run([sys.executable,"-B",HERE/"guest.py",name,"--model",path,
                            "--save",HERE/f"{name}.json.gz"],check=True)
        if args.suite:
            subprocess.run([sys.executable,"-B",HERE.parent/"revisit/check_guest.py",name,
                            "--readout","--suite","suite","--save"],check=True)
