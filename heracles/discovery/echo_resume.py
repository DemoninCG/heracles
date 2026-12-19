#!/usr/bin/env python3
"""D44b: issue W's previously unstarted commands, with a complete mailbox check."""
import hashlib
from pathlib import Path
import sys
import time
from unittest.mock import patch

import echo
from echo_boot import PASSIVE, SIZES, audit, cross, digest, load, save

TARGET = echo.DATA/"W-live.json"
ORIGINAL = echo.script


def script(spec):
    s = ORIGINAL(spec)
    old = "if s:read_u32(p + 8) == 1 and s:read_u32(p + 56) ~= 0 then"
    assert s.count(old)==1
    sizes = " or ".join(f"tt == {n}" for n in SIZES)
    new = f"""local tt = s:read_u32(p + 56)
            if s:read_u32(p + 8) == 1 and ({sizes}) then
                assert(tt == 1572864, "smaller table")
                assert(ram:sub(i + 12, i + 55) == string.rep("\\0", 44))
                assert(ram:sub(i + 60, i + 255) == string.rep("\\0", 196))"""
    return s.replace(old,new)


def config():
    assert digest(PASSIVE)=="baccb631d68a016e3cb9db3556eaf3122ffa50fcb33cc7b16c279c6e425c7be8"
    trace = audit()
    cfg = echo.config("W-mame")
    return dict(cfg,lua=hashlib.sha256(script(cfg["layout"]).encode()).hexdigest(),
                passive=digest(PASSIVE),reader=digest(Path(__file__)),locator=trace)


def verify():
    r = load(TARGET)
    assert r["manifest"]==config()
    data = echo.decode(r)
    boot = r["raw"]["stdout"].splitlines()[0].split()
    f,p,root,_ = r["manifest"]["locator"]["complete"][0]
    assert [int(boot[i]) for i in (1,3,5)]==[f,p,root]
    return data


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["run"]):
        raise SystemExit("echo_resume.py [run] with assertions")
    if sys.argv[1:]:
        cfg = config()
        assert not TARGET.exists()
        src,b = echo.checked("W")
        assert digest(cross.MAME)==cfg["executable"] and digest(Path(cross.ROM_DEFAULT))==cfg["rom"]
        assert b["disk"]==cfg["disk"] and echo.threshold_result.result()==load(echo.PARENT/"result.json")
        start = time.monotonic()
        with patch.object(echo,"script",script):
            raw = echo.mame(src/"mac.dsk",cfg)
        save(TARGET,dict(manifest=cfg,raw=raw,seconds=round(time.monotonic()-start,3)))
        assert echo.checked("W")[1]==b
    print({k:sum(v) for k,v in verify().items()},digest(TARGET))
