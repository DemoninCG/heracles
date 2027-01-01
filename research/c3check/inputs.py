"""Pinned C3 inputs, read-only. No import of match runners or book generators."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ENGINE=ROOT/"heracles/engine"
SEARCH=HERE.parent/"search37"
BIG=HERE.parent/"bigdata"
F3=SEARCH/"build/engine-F3.c"
NET=BIG/"models/X2_WISE_P17_G2.nnue_data_v33.h"
LANES=BIG/"models/X2_WISE_P17_G2.nnue_lanes.h"
ZRT=BIG/"zrt_eval_v2.h"
OUT=HERE/"build"
GAMES=dict(C1="88f020024dcdab3e",C2="52fa785a3ac8a6f2",C3="895f92632cdff66f",
           L36="a5c25483b67ce092",S1="ca21c3b97da7ca86",S2="4322839531ad8163")
BOOKS={"dev":"6f6a50d09ad585ba","dev2":"f8bd68c750a48df6"}
PIN={F3:"f35d1eed0d9c7519",NET:"ae08456fe976a8ac",LANES:"8d411c5f5ebd5cb1",
     ZRT:"dab4cad97b8f89ae",SEARCH/"build/eval_masked.inc":"4eb4cc9272386fc5",
     ENGINE/"nnue.c":"c92605e0bb59e196",ENGINE/"tt.c":"ab3ac4ad28e6bf66",
     ENGINE/"board.c":"4afb3c89cc562403",ENGINE/"movegen.c":"812630f2f4159e51",
     ENGINE/"types.h":"430003d828dd2f1f",ENGINE/"tune.h":"10f515305af38c04",
     ENGINE/"nnue_config.h":"92193644f98d2b82",ENGINE/"board.h":"637996fbb4a4bf0f",
     ENGINE/"tt.h":"c51936ee65ca1745",ENGINE/"eval.c":"e0295ed7a3560d7c",
     HERE.parent/"simple/policy.h":"708cd21415ed2a5e",
     ROOT/"heracles/mac/nnue_lanes.py":"ba138b9e822aecd0",
     HERE.parent/"readout/bounds.py":"0124fe3e34c23e64"}


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def check(p,expected):
    if not digest(p).startswith(expected):
        raise ValueError(f"{p.name} input changed: {digest(p)}")


def parse(s):
    return {k:(v if k=="exe" else int(v)) for k,v in (t.split("=") for t in s.split())}


# Transcribed independently from round-table 39; only non-default settings.
C3=parse("malus=6 hbm=35 hdiv=6 butter=1 lmrh=9 lmrb=112 lmrd=709 cgain=288 wp=13 wc2=11 "
         "cstep=11 cclamp=296 rfp=87 rfpi=59 rfpc=10 fut=87 nmpg=34 nmpx=6 lmpn=1 qdelta=220 "
         "qlz=600 wc4=0 slot4=0 frc=1 ph=1 lfl=1 wone=8 zrt=1")


def settings():
    for path,expected in PIN.items(): check(path,expected)
    source=F3.read_text(encoding="utf8")
    default={n:int(v) for n,v in re.findall(r"\bP\((\w+),\s*(-?\d+)\)",source)}
    assert C3.keys()<=default.keys()
    h,_=archive("C3")
    assert parse(h["a"])==dict(C3,exe="f3-p17g2")
    return default|C3


def archive(tag):
    p=SEARCH/"matches"/(tag+".jsonl.gz")
    check(p,GAMES[tag])
    with gzip.open(p,"rt") as f:
        return json.loads(next(f)),list(map(json.loads,f))


def starts(book,first,n):
    from itertools import islice
    p=SEARCH/(book+".jsonl.gz")
    check(p,BOOKS[book])
    with gzip.open(p,"rt") as f:
        rows=list(map(json.loads,islice(f,first,first+n)))
    assert [r["id"] for r in rows]==list(range(first,first+n))
    return rows
