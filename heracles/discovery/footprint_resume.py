#!/usr/bin/env python3
"""D46b. Prove the audit-directory difference before the first transfer search."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
from pathlib import Path
import re
import struct
import sys
import tempfile
import time
from unittest.mock import patch

import footprint_data as data
import footprint_result as decision
from footprint_data import ARMS, DATA, HERE, PILOT, RUNS, digest, load, save

NOTE = struct.pack("<III4s",4,20,3,b"GNU\0")
NAMES = ("proofcheck.h","footprint_tree.h","footprint_check.h","orbit_tree.h","tt.c","search.c")
PAIR = DATA/"transfer-builds.json"
TARGET = DATA/"transfer.json"
ORIGINAL = decision.score.records


def inputs():
    items = {PILOT/"footprint-build.md":"d6a73bc5f5e26b1adc9394f2921dece135e61544e09e52bd62c7dde5072c95a9",
             HERE/"footprint_result.py":"3b0c23cbe342fddd568623f01da8f901257841d0f7b86815c788e8d297acd603",
             DATA/"design.json":"70142f2b080f332bd1606da8e235be4e6114bd2dd082b197e6e198b885b08ae9",
             DATA/"seal.json":"928790141c264e767ced2eab57906a5d9b3c4dc6a768f7d4debb58c8d24dad11"}
    assert all(digest(p)==h for p,h in items.items())
    return {p.name:h for p,h in items.items()} | {"resume":digest(Path(__file__))}


def canonical(raw,root):
    # Zero only the GNU note's SHA-1 payload and the six variable prefixes.
    prefix = str(root).encode()
    assert re.fullmatch(rb"/tmp/opencode/tmp[a-z0-9_]{8}",prefix)
    assert raw.startswith(b"\x7fELF\x02\x01") and raw.count(NOTE)==1 and raw.index(NOTE)==888
    assert raw.count(prefix)==len(NAMES)
    offsets = {name:raw.index(prefix+b"/audit/engine/"+name.encode()+b"\0") for name in NAMES}
    assert len(set(offsets.values()))==len(NAMES)
    buf = bytearray(raw)
    for i in offsets.values():
        buf[i:i+len(prefix)]=bytes(len(prefix))
    buf[904:924]=bytes(20)
    info = dict(raw=sha256(raw).hexdigest(),directory=str(root),paths=offsets,note=904,
                build_id=raw[904:924].hex(),canonical=sha256(buf).hexdigest())
    return bytes(buf),info


def compare(a,b,roots):
    assert a["directory"]==roots[0] and b["directory"]==roots[1] and roots[0]!=roots[1]
    assert a["paths"]==b["paths"] and a["canonical"]==b["canonical"]
    assert a["raw"]!=b["raw"] and a["build_id"]!=b["build_id"]


def paired(root):
    pair = dict(inputs=inputs(),first=data.compile_all(root,RUNS),audit={})
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as other:
        pair["second"] = data.compile_all(Path(other),list(ARMS))
        pair["roots"] = [str(root),other]
        images = {}
        for k in ARMS:
            x,a = canonical((root/k).read_bytes(),root)
            y,b = canonical((Path(other)/k).read_bytes(),other)
            compare(a,b,pair["roots"])
            assert x==y
            pair["audit"][k]=[a,b]
            images[k]=x
    check(pair,images)
    for k,x in images.items():
        with (DATA/f"normalized-{k}.gz").open("xb") as f:
            f.write(gzip.compress(x,mtime=0))
    save(PAIR,pair)
    return verify()


def check(pair,images):
    assert pair["inputs"]==inputs()
    base = load(DATA/"design.json")["builds"]
    assert list(base)==list(pair["first"])==RUNS
    assert list(pair["second"])==list(pair["audit"])==list(ARMS)
    for k,design in base.items():
        if k not in ARMS:
            assert pair["first"][k]==design
            continue
        a,b = pair["audit"][k]
        compare(a,b,pair["roots"])
        for which,info in (("first",a),("second",b)):
            assert pair[which][k]==dict(design,binary=info["raw"])
            buf = bytearray(images[k])
            prefix = info["directory"].encode()
            for i in info["paths"].values():
                buf[i:i+len(prefix)]=prefix
            buf[904:924]=bytes.fromhex(info["build_id"])
            assert canonical(bytes(buf),info["directory"])==(images[k],info)


def verify():
    pair = load(PAIR)
    check(pair,{k:gzip.decompress((DATA/f"normalized-{k}.gz").read_bytes()) for k in ARMS})
    return pair["first"]


def collect():
    assert not any(DATA.glob("transfer*")) and not any(DATA.glob("normalized-*"))
    decision.audit()
    start = time.monotonic()
    commands = data.stream(data.panel("transfer"))
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        builds = paired(root)
        assert all(digest(root/k)==builds[k]["binary"] for k in RUNS)
        with ThreadPoolExecutor(5) as pool:
            runs = dict(zip(RUNS,pool.map(lambda a:data.observe(root,"transfer",a,commands),RUNS),strict=True))
    rec = dict(inputs=data.pins(),fields=data.FIELDS,checks=data.AUDIT,event=data.EVENT,caps=list(data.CAPS),
               seal=digest(DATA/"seal.json"),pair=digest(PAIR),builds=builds,runs=runs,
               work=sum(r["work"] for r in runs.values()),seconds=round(time.monotonic()-start,3))
    save(TARGET,rec)
    records("transfer")
    print(rec["work"],rec["seconds"],digest(PAIR),digest(TARGET))


def records(which):
    if which=="design":
        return ORIGINAL(which)
    # D46b replaces only the transfer record reader. Verify all original
    # fields against the checked design and the real transfer executables.
    assert which=="transfer"
    r = load(TARGET)
    design = ORIGINAL("design")
    assert all(r[k]==design[k] for k in ("inputs","fields","checks","event","caps"))
    assert r["seal"]==digest(DATA/"seal.json") and r["pair"]==digest(PAIR)
    assert r["builds"]==verify() and len({v["binary"] for v in r["builds"].values()})==len(RUNS)
    runs = r["runs"]
    assert list(runs)==RUNS
    for k,v in runs.items():
        assert v["code"]==0 and len(v["lines"])==2*data.SIZE
        assert v["work"]==sum(int(l.split()[-1]) for l in v["lines"])
        if k in ARMS:
            assert v["events"]==digest(DATA/f"transfer-{k}.gz")
            assert v["lines"]==runs["plain" if k=="G" else "fast"+k]["lines"]
        else:
            assert v["events"] is None
    assert r["work"]==sum(v["work"] for v in runs.values())<=data.SIZE*sum(data.CAPS)*len(RUNS)
    return r


def result():
    with patch.object(decision.score,"records",records):
        return decision.result()


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["transfer"],["result"]):
        raise SystemExit("footprint_resume.py [transfer|result] with assertions")
    if sys.argv[1:]==["transfer"]:
        collect()
    else:
        start = time.monotonic()
        r = result()
        f = DATA/"result.json"
        if sys.argv[1:]:
            save(f,r)
        else:
            assert r==load(f)
        print(decision.score.metrics(r["transfer"]))
        print({k:v for k,v in r.items() if k!="transfer"},digest(f),round(time.monotonic()-start,3))
