#!/usr/bin/env python3
"""D44: same-wire comparison on strict JIT and a second execution model."""
import hashlib
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

import cross
import spool_check
import threshold_result
from cross import HERE, HOME, PILOT, digest, load, save
from threshold_build import checked

LOCK = PILOT/"echo.md"
DATA = PILOT/"echo"
PARENT = PILOT/"threshold"
SECOND = PILOT/"package-transfer.json"
INDICES = dict(cross.INDICES,transfer=list(range(0,96,12)))
TAGS = [arm+"-"+mode for arm in "GW" for mode in ("strict","mame")]


def subset(d30=cross.subset):
    jobs,expected = d30()
    w = load(SECOND)
    assert w["nodes"]==65536 and len(w["lines"])==len(w["host"])==96
    for i in INDICES["transfer"]:
        line = w["lines"][i]
        assert line[0] not in "!?+"
        jobs.extend([(4,0),(1,line),(3,w["nodes"])])
        answer = w["host"][i].split()[-4:]
        assert int(answer[3])==(43 if i==12 else w["nodes"])
        expected.append((len(jobs),answer))
    return jobs,expected


def layout():
    # D30's old dense row pointers and bank limits no longer apply.
    base = spool_check.indices()
    spec = spool_check.size()
    return dict(a=4*(4096+int(base[2,1])),b=4*(4096+int(base[2,34])),
                lo=4*spec["directory"],hi=4*spec["words"],size=spec["bytes"])


def script(spec):
    s = cross.LUA.read_text()
    s = s.replace("bank + 588288",f"bank + {spec['size']}",1)
    test = f"""    assert(a == bank + {spec['a']} and b == bank + {spec['b']})
    assert(delta >= bank + {spec['lo']} and delta + 96 <= bank + {spec['hi']})
    assert((delta - bank - {spec['lo']}) % 96 == 0)"""
    s = s.replace("    assert(delta >= bank + 213504 and delta + 96 <= bank + 588288)",test)
    assert "588288" not in s and test in s and "== 0x100000000" in s
    return s


def config(tag):
    assert digest(LOCK)=="b89fb59d4c256b5965edaa44183bfd5232b4494a13bb403953e3569419611fc2"
    assert digest(PARENT/"result.json")=="7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514"
    assert digest(SECOND)=="7a7922b65be3dcbebbb2985ea73504b0ab48d20ab4cfce501149ba88e86aa21c"
    arm,mode = tag.split("-")
    cfg = cross.manifest("Q-strict" if mode=="strict" else "Q")
    rec = load(PARENT/f"{arm}.json")
    audit = load(PARENT/f"{arm}-audit.json")
    assert cfg["bank"]==audit["physical"]["boot"]["bank"]
    assert rec["application"]==audit["application"] and ("gate" in audit["link"])==(arm=="G")
    assert load(PARENT/"W.json")["wire"]==load(PARENT/"G.json")["wire"]
    spec = layout()
    commands = lua = None
    if mode=="mame":
        with patch.object(cross,"subset",subset):
            commands = hashlib.sha256(cross.commands(cfg).encode()).hexdigest()
        lua = hashlib.sha256(script(spec).encode()).hexdigest()
    paths = [LOCK,Path(__file__),HERE/"spool_check.py",HERE/"spool_build.py",
             SECOND,PARENT/"result.json",PARENT/f"{arm}.json",PARENT/f"{arm}-audit.json",
             PARENT/f"{arm}-jit.json",PILOT/"loom/result.json",PILOT/"spool/build.json"]
    return dict(cfg,tag=tag,arm=rec["name"],disk=rec["disk"],layout=spec,indices=INDICES,
                lua=lua,commands=commands,
                inputs={str(p.relative_to(HOME)):digest(p) for p in paths})


def strict(disk,cfg):
    rows = {}
    for name,w in dict(cross.workloads(),transfer=load(SECOND)).items():
        mac = cross.Strict(disk,cfg)
        def read(p):
            return int.from_bytes(mac._peek_bytes(p,4),"big")
        bank = read(mac.mb_addr+cfg["bank"])
        a,b = (read(bank+4*i) for i in (0x201,0x222))
        assert (a-bank,b-bank)==(cfg["layout"]["a"],cfg["layout"]["b"])
        witness = [bank,a,b,read(a+4*34),read(b+4)]
        cross.guest_check(cfg["arm"],w["lines"],w["nodes"],w["host"],mac)
        rows[name] = dict(witness=witness,answers=mac.answers)
    return rows


def mame(disk,cfg):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        f = Path(tmp)/"cross.lua"
        f.write_text(script(cfg["layout"]))
        assert digest(f)==cfg["lua"]
        with patch.multiple(cross,LUA=f,subset=subset):
            return cross.mame(disk,cfg)


def decode(record):
    cfg,raw = record["manifest"],record["raw"]
    spec = cfg["layout"]
    if cfg["tag"].endswith("-strict"):
        ticks = {}
        for s,w in dict(cross.workloads(),transfer=load(SECOND)).items():
            root,a,b,d,neg = raw[s]["witness"]
            assert 0<root<=4194304-spec["size"] and not root%2
            assert (a-root,b-root)==(spec["a"],spec["b"]) and d+neg==2**32
            assert spec["lo"]<=d-root<=spec["hi"]-96 and not (d-root-spec["lo"])%96
            rows = raw[s]["answers"]
            for v,line in zip(rows,w["host"],strict=True):
                assert len(v)==5 and v[:4]==line.split()[-4:] and v[4]>=0
            ticks[s] = [v[4] for v in rows]
        assert sum(map(len,ticks.values()))==299
        return ticks
    jobs,expected = subset()
    assert raw["code"]==0 and "FAIL" not in raw["stdout"] and not raw["stderr"]
    lines = [s.split() for s in raw["stdout"].splitlines() if s and not s.startswith("Average speed:")]
    assert lines[0][0]=="BOOT" and lines[-1]==["DONE",str(len(jobs))]
    frame,tick,mb,tt,bank = map(int,lines[0][1:])
    assert tt==1572864 and 0<mb<4194304 and 0<bank<=4194304-spec["size"] and not bank%2
    last = frame+cfg["settle"]
    ticks,delivery,drift = [],[],[]
    for r,(i,ans) in zip(lines[1:-1],expected,strict=True):
        assert r[:6]==["SEARCH",str(i),*ans],(r,i,ans)
        inner,start,end,a,b,p = map(int,r[6:])
        assert last<=a<b and tick<=start<=end and end-start>=inner>=0 and p==bank
        assert inner or ans[-1]=="43"
        last,tick = b,end
        ticks.append(inner)
        delivery.append(end-start-inner)
        drift.append(b-a-(end-start))
    assert len(ticks)==21
    return dict(ordinary=ticks[:7],late=ticks[7:13],transfer=ticks[13:],
                delivery=delivery,frame_minus_ticks=drift)


def run(tag):
    cfg = config(tag)
    assert threshold_result.result()==load(PARENT/"result.json")
    path,b = checked(tag[0])
    assert b["disk"]==cfg["disk"] and digest(Path(cross.ROM_DEFAULT))==cfg["rom"]
    use_strict = tag.endswith("-strict")
    assert digest(Path(cross.MAXPLUS_DEFAULT) if use_strict else cross.MAME)==cfg["executable"]
    target = DATA/f"{tag}.json"
    DATA.mkdir(exist_ok=True)
    assert not target.exists()
    start = time.monotonic()
    raw = (strict if use_strict else mame)(path/"mac.dsk",cfg)
    rec = dict(manifest=cfg,raw=raw,seconds=round(time.monotonic()-start,3))
    save(target,rec)
    assert checked(tag[0])[1]==b and config(tag)==cfg
    print(tag,{k:sum(v) for k,v in decode(rec).items()},rec["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in TAGS:
        raise SystemExit("use echo.py "+"|".join(TAGS)+" with assertions")
    run(sys.argv[1])
