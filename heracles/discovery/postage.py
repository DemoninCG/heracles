#!/usr/bin/env python3
"""D57. Frozen writer cost models, external timing and chronological guest replay."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys
import time
from unittest.mock import patch

from edge_check import symbols
from imprint_build import DATA as P, HERE, HOME, PILOT, checked, digest, load, parent, save
import imprint_result
import inherit
import stamp
import stamp_resume as resume
from tariff import DATA as CONTROL, MODES, TEST, Y, dot, echo, echo_resume, fit

LOCK = PILOT/"postage.md"
DATA = PILOT/"postage"
SEAL = DATA/"predictions.json"
BUILD = dict(Y=Y,P=P)
KEYS = ("move","score","depth","nodes")


def pins():
    assert digest(LOCK)=="62889c56b0d36897c1501200acb1eeee3f6ae100d692327d1430a14b5ac745dd"
    assert digest(P/"nomination.json")=="5ac42b30882a35f3f00640670d333512fb8b394f3a80ded392f6fb119eea4a8d"
    assert digest(P/"result.json")=="f882476abc00370f24d8de7c9d6e8488cf05b234c2a3c14a4e7ef22a03e6bd39"
    assert digest(CONTROL/"result.json")=="1f3e925f92c03c02ccb0af4c986ebdb18d16c3b424da465034e557e3281b5485"
    assert digest(stamp.RESULT)=="6b370a92502bedd652087fdd617cddb07017193f755fb5cbf9a88f36c99f1b29"
    assert load(P/"result.json")["development"]=="d56-P"
    assert load(stamp.RESULT)["dense_required"]
    assert load(inherit.RECORD)["inputs"]==inherit.pins()
    paths = [Path(__file__),LOCK,CONTROL/"result.json",stamp.RESULT,stamp.RAW,resume.FIRST,
             P/"nomination.json",P/"result.json",inherit.RECORD,echo.cross.DATA/"result.json",
             HOME/"match/mac_driver.py",HERE/"tariff.py",HERE/"echo_resume.py",HERE/"echo.py",
             HERE/"stamp.py",HERE/"stamp_resume.py",HERE/"imprint_result.py",HERE/"edge_check.py"]
    for a,folder in BUILD.items():
        paths.extend(folder/f"{a}{tag}.json" for tag in ("","-audit","-jit"))
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def histories():
    records = []
    for i,c,ply,prefix,legal,turns in inherit.cases():
        for who,turn in zip("RY",turns,strict=True):
            steps = []
            for k in legal:
                t = turn[k-10]
                n,d = inherit.stop(t)
                steps.append([k,n or t["nodes"]+64,d,*[t[f] for f in KEYS]])
            assert steps[-1][0]==ply-1==len(prefix)
            records.append(dict(index=i,black=c,source=who,prefix=prefix,steps=steps))
    assert len(records)==128 and sum(len(r["steps"]) for r in records)==1004
    assert sum(v[-1] for r in records for v in r["steps"])==100425351
    assert 2*sum(v[1] for r in records for v in r["steps"])<=201000000
    return records


def features(row):
    d = dict(zip(stamp.FIELDS,row,strict=True))
    v = [d["writes"],d["match0"]+d["match1"],d["protect"],d["empty"],d["two"]]
    return dict(calls=v[:1],three=v[:3],five=v)


def plan():
    inputs = pins()
    assert imprint_result.result()==load(P/"result.json")
    assert resume.score()==load(stamp.RESULT)
    earlier = load(resume.FIRST)["observations"]
    jobs = histories()
    x = {}
    y = load(Y/"Y-jit.json")["ticks"]
    for s in echo.INDICES:
        x[s] = [dict(features(v),elapsed=[t]) for v,t in zip(earlier[s]["stats"],y[s],strict=True)]
    x.update(dense=[],sparse=[])
    # Cases on leg zero come from two runs. join() excludes the bad
    # sparse case and checks every repeated chronological observation.
    raw = load(stamp.RAW)["observations"]
    for i in range(64):
        r = raw[str(i)]
        if i==0:
            r = resume.join(next(resume.jobs()),r)
        start = 0
        for record in jobs[2*i:2*i+2]:
            end = start+len(record["steps"])
            for j,step in enumerate(record["steps"],start):
                assert r["lines"][2*j].split()[-4:]==list(map(str,step[3:]))
            assert r["lines"][2*end-2:2*end]==r["lines"][2*end:2*end+2]
            x["dense"].append(features(r["stats"][end-1]))
            x["sparse"].append(features(r["stats"][end]))
            start = end+1
        assert start==len(r["stats"])
    train = load(P/"P-jit.json")["ticks"]["ordinary"]
    delta = [v-w for v,w in zip(y["ordinary"],train,strict=True)]
    assert len(delta)==56
    models = {}
    for name in x["ordinary"][0]:
        coef = fit([row[name] for row in x["ordinary"]],delta)
        pred = {s:[str(dot(coef,row[name])) for row in rows]
                for s,rows in x.items() if s!="ordinary" and name in rows[0]}
        models[name] = dict(coef=list(map(str,coef)),pred=pred)
    same = [a["three"]==b["three"] for a,b in zip(x["dense"],x["sparse"],strict=True)]
    return dict(inputs=inputs,models=models,same=same,jobs=jobs,scale=load(echo.cross.DATA/"result.json")["fit"])


def config(mode):
    seal = load(SEAL)
    assert seal["inputs"]==pins()
    a = mode if mode in BUILD else "P"
    b = load(BUILD[a]/f"{a}.json")
    audit = load(BUILD[a]/f"{a}-audit.json")
    assert audit["application"]==b["application"]
    bank = audit["physical"]["boot"]["bank"]
    common = dict(arm=b["name"],disk=b["disk"],application=b["application"],bank=bank,
                  predictions=digest(SEAL))
    if mode in BUILD:
        cfg = echo.cross.manifest("Q-strict")
        return dict(common,tag=a,workers=6,rom=cfg["rom"],executable=cfg["executable"],
                    core="jit",scale=.95)
    assert mode in MODES
    cfg = dict(echo.config("G-"+mode),**common,tag="P-"+mode)
    if mode=="mame":
        with patch.object(echo.cross,"subset",echo.subset):
            cfg["commands"] = sha256(echo.cross.commands(cfg).encode()).hexdigest()
        cfg["lua"] = sha256(echo_resume.script(cfg["layout"]).encode()).hexdigest()
    return cfg


def replay(disk,job):
    answers = []
    try:
        mac = echo.cross.HeraclesMacWorker(str(disk))
        try:
            assert mac.tt_bytes==1572864
            mac.reset_snapshot()
            mac.new_game()
            pos = 0
            for k,n,d,*ref in job["steps"]:
                for move in job["prefix"][pos:k]:
                    mac.play_move(move)
                pos = k
                r = mac.search(0,0,max_nodes=n,max_depth=d)
                submitted = [r[f] for f in KEYS]
                answers.append([*submitted,r["ticks"]])
                assert submitted==ref,(k,submitted,ref)
        finally:
            mac.close()
    except Exception as exc:
        return dict(answers=answers,error=repr(exc))
    return dict(answers=answers)


def verify(rows,jobs):
    work = 0
    for r,j in zip(rows,jobs,strict=True):
        assert "error" not in r,r
        for ans,step in zip(r["answers"],j["steps"],strict=True):
            assert len(ans)==5 and ans[:4]==step[3:] and ans[4]>=0
            assert ans[4] or ans[3]==1
            work+=ans[3]
    assert work==100425351
    return [[v[4] for v in r["answers"]] for r in rows]


def run(mode):
    target = DATA/(mode+".json")
    assert not target.exists()
    cfg = config(mode)
    name = mode if mode in BUILD else "P"
    check = parent.checked if name=="Y" else checked
    src,b = check(name)
    names,_ = symbols(src,"Q")
    assert names["edge_bank"][0]-names["g_mailbox"][0]==cfg["bank"]
    assert all(b[k]==cfg[k] for k in ("disk","application"))
    tool = echo.cross.MAME if mode=="mame" else Path(echo.cross.MAXPLUS_DEFAULT)
    assert digest(tool)==cfg["executable"] and digest(Path(echo.cross.ROM_DEFAULT))==cfg["rom"]
    start = time.monotonic()
    disk = src/"mac.dsk"
    if mode in BUILD:
        jobs = histories()
        assert jobs==load(SEAL)["jobs"]
        raw = []
        with ThreadPoolExecutor(cfg["workers"]) as pool:
            for i in range(0,len(jobs),cfg["workers"]):
                raw.extend(pool.map(lambda j:replay(disk,j),jobs[i:i+cfg["workers"]]))
                if any("error" in r for r in raw):
                    break
    else:
        with patch.object(echo,"script",echo_resume.script):
            raw = getattr(echo,mode)(disk,cfg)
    rec = dict(manifest=cfg,raw=raw,seconds=round(time.monotonic()-start,3))
    save(target,rec)
    assert check(name)[1]==b and cfg==config(mode)
    if mode in BUILD:
        ticks = verify(raw,jobs)
        print(len(ticks),sum(map(len,ticks)),sum(map(sum,ticks)))
    else:
        print({k:sum(v) for k,v in echo.decode(rec).items()})
    print(mode,rec["seconds"],"s",digest(target))


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ("seal",*MODES,*BUILD):
        raise SystemExit("postage.py seal|strict|mame|Y|P with assertions")
    if sys.argv[1]=="seal":
        r = plan()
        DATA.mkdir(exist_ok=False)
        save(SEAL,r)
        print(len(r["jobs"]),sum(r["same"]),digest(SEAL))
    else:
        run(sys.argv[1])
