"""Generate sampled write records, then independently check both H scores."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from model import OUT, HERE, original

sys.path.insert(0, str(HERE.parent / "live"))
from run import NET, NET_HASH, prefix
from live_build import build, EXE
from positions import read, write

COLLECT = EXE.parent / ("collect.exe" if os.name == "nt" else "collect")
TYPE = np.dtype([("fields","<i2",24),("q","u1",224)])
NAMES = ("id node ply depth iteration phase side material h s hflip sflip "
         "alpha beta writerQ auxiliary mainReads qReads gapQ rangeQ gapM rangeM cutoffQ exactQ").split()
BUCKETS = np.array([0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7])


def fields(data):
    return dict(zip(NAMES, data["fields"].T, strict=True))


def groups(x):
    return BUCKETS[x["phase"].clip(0,24)]


def score(data, bias, table, flip=False):
    x = fields(data)
    head = groups(x)
    offsets = 2*head[:,None] + int(flip)
    lane = np.arange(112)
    total = bias[head].astype(np.int32)
    for side in (0, 1):
        q = data["q"][:,side*112:(side+1)*112]
        total += table[offsets ^ side, lane, q].sum(axis=1,dtype=np.int32)
    return (total >> 4) + (-x["material"] if flip else x["material"])


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def collect(split, rows, start):
    temp = OUT / f"{split}-{start}.tmp"
    payload = "".join(f"{r['id']}\t{prefix(r)}" for r in rows)
    out = subprocess.run([COLLECT, NET, "16384","collect",temp],
                         input=payload, text=True, stdout=subprocess.PIPE, check=True)
    summary = [list(map(int,line.split())) for line in out.stdout.splitlines()]
    assert [r[0] for r in summary] == [r["id"] for r in rows]
    assert temp.stat().st_size == sum(r[3] for r in summary) * TYPE.itemsize
    return temp, summary


def verify(split):
    path = OUT / f"{split}.dat"
    records = np.memmap(path, mode="r", dtype=TYPE)
    bias, table = original()
    for i in range(0, len(records), 8192):
        batch = records[i:i+8192]
        x = fields(batch)
        assert np.array_equal(score(batch,bias,table), x["h"])
        assert np.array_equal(score(batch,bias,table,True), x["hflip"])
        assert np.all(x["mainReads"] + x["qReads"] > 0)
        assert np.all(x["alpha"] < x["beta"])
    x = fields(records)
    return {"records":len(records),"sha256":file_hash(path),"buckets":np.bincount(groups(x),minlength=8).tolist(),
            "q":int(x["writerQ"].sum()),"auxiliary":int(x["auxiliary"].sum()),
            "qRange":int((x["rangeQ"]<32767).sum()),"qNear":int((x["rangeQ"]<=24).sum())}


def produce(split, workers, recreate):
    t = time.monotonic()
    history = HERE / "data" / (split + ".jsonl.gz")
    cases = read(history)
    target = OUT / f"{split}.dat"
    if target.exists():
        raise FileExistsError(target)
    log = HERE / "data" / f"{split}-searches.jsonl.gz"
    report = HERE / "data" / f"{split}-labels.json"
    if not recreate and (log.exists() or report.exists()):
        raise FileExistsError("Use --recreate to compare with the archive")
    assert hashlib.sha256(NET.read_bytes()).hexdigest() == NET_HASH
    stride = 256
    records = []
    with ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(collect, split, cases[i:i+stride], i) for i in range(0, len(cases), stride)]
        with target.with_suffix(".part").open("wb") as stream:
            for job in jobs:
                temp, entries = job.result()
                records += entries
                with temp.open("rb") as source:
                    for chunk in iter(lambda:source.read(1<<20), b""):
                        stream.write(chunk)
                temp.unlink()
    target.with_suffix(".part").rename(target)
    info = verify(split)
    assert [r[0] for r in records] == list(range(len(cases)))
    info["searches"] = len(cases)
    info["neural"] = sum(r[2] for r in records)
    if recreate:
        assert info == json.loads(report.read_text())
        assert records == read(log)
    else:
        with report.open("x") as dest:
            json.dump(info,dest,indent=2)
            dest.write("\n")
        write(log, records)
    print(split,info, round(time.monotonic()-t,1),"seconds",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--recreate", action="store_true")
    parser.add_argument("-j",type=int,default=2)
    parser.add_argument("split",nargs="+",choices=("fit","valid","measure"))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.build:
        build(COLLECT)
    for split in args.split:
        produce(split, args.j, args.recreate)
