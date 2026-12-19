#!/usr/bin/env python3
"""D52. Fit exact ordinary-only event prices before independent emulator runs."""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys
import time
from unittest.mock import patch

import balance_result
import bargain
import echo
import echo_resume
from balance_build import DATA as Y, HERE, HOME, PILOT, checked, digest, load, save

LOCK = PILOT/"tariff.md"
DATA = PILOT/"tariff"
SEAL = DATA/"predictions.json"
G = echo.PARENT
MODES = ("strict","mame")
TEST = ("late","transfer")


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def fit(rows,target):
    """Small full-rank normal system with rational elimination and residual check."""
    columns = list(zip(*rows,strict=True))
    a = [[Fraction(dot(x,y)) for y in columns+[target]] for x in columns]
    for i,r in enumerate(a):
        scale = r[i]
        assert scale>0
        r[:] = [x/scale for x in r]
        for j,s in enumerate(a):
            if j!=i:
                s[:] = [x-s[i]*y for x,y in zip(s,r,strict=True)]
    coef = [r[-1] for r in a]
    residual = [y-dot(x,coef) for x,y in zip(rows,target,strict=True)]
    assert all(dot(x,residual)==0 for x in columns)
    return coef


def plan():
    assert digest(LOCK)=="c55a85b7a64ee855be2049c54f8e71e43d2b5d34a731a522fa6d3da5dfb99534"
    assert digest(Y/"result.json")=="402586243fc1012515162db8e2c8c334e29f67bb0077c68fd9146ec1b07e9dab"
    assert digest(echo.DATA/"result.json")=="1afbbe4faa22fda4b24b3ea18f6995437c073ea1e3a7f13976526fefaf17a6ae"
    assert digest(bargain.RAW)=="36af6ec51a69334c26e7e067d2787247c6e73ebb4bf7d63cb243908ff409d80e"
    raw = load(bargain.RAW)
    assert bargain.score(raw)==load(bargain.RESULT)
    g = load(G/"G-jit.json")["ticks"]
    train = load(Y/"Y-jit.json")["ticks"]["ordinary"]
    assert len(train)==56
    diff = [a-b for a,b in zip(g["ordinary"],train,strict=True)]
    def features(s):
        rows = raw["suites"][s]
        assert rows["lines"]==(load(echo.SECOND) if s=="transfer" else echo.cross.workloads()[s])["host"]
        for t,v in zip(g[s],rows["rows"],strict=True):
            d = dict(zip(raw["fields"],v,strict=True))
            calls = sum(v[:5])
            yield dict(elapsed=[t],calls=[calls],
                       events=[calls,d["scans"],d["scans"]-d["pawns"],d["avoid"],d["f_list"]])
    x = {s:list(features(s)) for s in echo.INDICES}
    models = {}
    for name in x["ordinary"][0]:
        coef = fit([r[name] for r in x["ordinary"]],diff)
        pred = {s:[str(dot(coef,r[name])) for r in x[s]] for s in TEST}
        models[name] = dict(coef=list(map(str,coef)),pred=pred)
    files = [LOCK,Path(__file__),Y/"result.json",Y/"Y.json",Y/"Y-audit.json",Y/"Y-jit.json",
             G/"G-jit.json",echo.DATA/"result.json",bargain.RAW,bargain.RESULT,
             HERE/"balance_result.py",HERE/"echo_resume.py",HERE/"echo.py",HERE/"bargain.py"]
    return dict(inputs={str(p.relative_to(HOME)):digest(p) for p in files},models=models)


def config(mode):
    assert mode in MODES and load(SEAL)==plan()
    cfg = echo.config("G-"+mode)
    b,a = load(Y/"Y.json"),load(Y/"Y-audit.json")
    assert a["application"]==b["application"] and a["physical"]["boot"]["bank"]==cfg["bank"]
    if mode=="mame":
        cfg["lua"] = sha256(echo_resume.script(cfg["layout"]).encode()).hexdigest()
    return dict(cfg,tag="Y-"+mode,arm=b["name"],disk=b["disk"],predictions=digest(SEAL))


def run(mode):
    target = DATA/(mode+".json")
    assert not target.exists()
    cfg = config(mode)
    assert balance_result.result()==load(Y/"result.json")
    src,b = checked("Y")
    tool = Path(echo.cross.MAXPLUS_DEFAULT) if mode=="strict" else echo.cross.MAME
    assert digest(tool)==cfg["executable"] and digest(Path(echo.cross.ROM_DEFAULT))==cfg["rom"]
    start = time.monotonic()
    with patch.object(echo,"script",echo_resume.script):
        raw = getattr(echo,mode)(src/"mac.dsk",cfg)
    rec = dict(manifest=cfg,raw=raw,seconds=round(time.monotonic()-start,3))
    save(target,rec)
    assert checked("Y")[1]==b and cfg==config(mode)
    print(mode,{k:sum(v) for k,v in echo.decode(rec).items()},rec["seconds"],"s",digest(target))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["seal"],["strict"],["mame"]):
        raise SystemExit("tariff.py seal|strict|mame with assertions")
    if sys.argv[1]=="seal":
        r = plan()
        DATA.mkdir(exist_ok=False)
        save(SEAL,r)
        print(digest(SEAL),{k:list(map(lambda x:float(Fraction(x)),v["coef"])) for k,v in r["models"].items()})
    else:
        run(sys.argv[1])
