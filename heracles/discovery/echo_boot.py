#!/usr/bin/env python3
"""D44b. Diagnose a false mailbox without issuing any guest command."""
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

import echo
from echo import DATA, HERE, PILOT, checked, cross, digest, load, save

LOCK = PILOT/"echo-boot.md"
LUA = HERE/"echo_boot.lua"
FAIL = DATA/"W-mame.json"
PASSIVE = DATA/"passive.json"
SIZES = (1572864,786432,393216,196608,98304,24576)


def pins():
    assert digest(LOCK)=="c577c1a789e9b99c4988a13285db0df0c8eb778862e69b25b86977de99642214"
    assert digest(FAIL)=="6b93748aca3713057e5686c26215b3eb4d04ce9ec12a4a39686393fd6b602c96"
    first = load(FAIL)
    assert first["manifest"]==echo.config("W-mame")
    assert first["raw"]["stdout"].splitlines()[0]=="FAIL\tcross.lua:9: assertion failed!"
    return {p.name:digest(p) for p in (LOCK,LUA,FAIL,Path(__file__))}


def capture():
    info = pins()
    assert not PASSIVE.exists()
    cfg = load(FAIL)["manifest"]
    src,rec = checked("W")
    assert digest(cross.MAME)==cfg["executable"] and digest(Path(cross.ROM_DEFAULT))==cfg["rom"]
    disk = src/"mac.dsk"
    data = disk.read_bytes()
    assert data.count(b"HRC1MAIL")==1 and data.index(b"HRC1MAIL")==808940
    sector = data[512*1579:512*1580]
    assert sector[-20:]==b"HRC1MAIL"+(1).to_bytes(4,"big")+bytes(8)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        script = Path(tmp)/"cross.lua"
        script.write_text(LUA.read_text().replace("SECTOR","".join(f"\\x{x:02x}" for x in sector)))
        start = time.monotonic()
        with patch.multiple(cross,LUA=script,subset=echo.subset):
            raw = cross.mame(disk,cfg)
        r = dict(inputs=info,sector=echo.hashlib.sha256(sector).hexdigest(),lua=digest(script),
                 raw=raw,seconds=round(time.monotonic()-start,3))
    save(PASSIVE,r)
    assert checked("W")[1]==rec


def audit():
    trace = load(PASSIVE)
    assert trace["inputs"]==pins()
    raw = trace["raw"]
    assert not raw["code"] and not raw["stderr"] and "FAIL" not in raw["stdout"]
    frames,old,new = [],[],[]
    for line in raw["stdout"].splitlines():
        if line.startswith("Average speed:"):
            continue
        kind,*data = line.split()
        if kind=="FRAME":
            frames.append(int(data[0]))
            continue
        assert kind=="COPY"
        f,p,v,cmd,status,size,sector,zero,root,a,b,d,neg = map(int,data)
        assert f==120*(len(frames)+1)
        if v!=1 or not size:
            continue
        old.append([f,p,size,sector,zero])
        if size not in SIZES:
            continue
        assert zero and not cmd and not status and not p%2 and size==SIZES[0]
        assert 0<root<=4194304-564592 and not root%2 and (a-root,b-root)==(19884,16948)
        assert d+neg==2**32 and 58736<=d-root<=433520-96 and (d-root-58736)%96==0
        new.append([f,p,root,d])
    assert frames==list(range(120,4081,120))
    assert old[0][2] not in SIZES and old[0][3]==1 and old[0][0]<new[0][0]
    assert [r[0] for r in new]==list(range(new[0][0],4081,120)) and new[0][0]<=3960
    assert len({tuple(r[1:]) for r in new})==1
    return dict(original=old,complete=new)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["capture"]):
        raise SystemExit("echo_boot.py [capture] with assertions")
    if sys.argv[1:]:
        capture()
    print(audit(),digest(PASSIVE))
