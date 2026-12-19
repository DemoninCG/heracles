#!/usr/bin/env python3
"""D25. Lock one-fit choices before generating the new evaluation windows."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import subprocess
import sys

import numpy as np

from audit import verify_request
from capacity_score import thresholds
from island_score import check
from islands import DATA as PAST, PARENT, PILOT, HERE, SUITES, digest, load, predict, reference, save, variant
from round import MODELS, generate, sha

LOCK = PILOT/"recovery-fit.md"
DATA = PILOT/"recovery-fit"
SLOTS = ("G3","F+2","F+3","M1","M2")
MODE = ("base","windows")
ARMS = ("D","G2","L")
ORDERS = ((2,4,0,3,1),(1,3,4,2,0))
IDS = ["p7","p3","p1","p9","p5"]
TASK = ("Choose the one ID most likely to have the lowest mean late threshold "
        "disagreement rate after training, on the unseen histories.")


def menu():
    previous = check()
    eligible = [k for k,v in previous["summary"]["slots"].items() if v["first"] and v["credit"]>=5]
    assert eligible==list(SLOTS) and previous["summary"]["nominee"]==SLOTS[0]
    assert digest(PARENT/"panels.npz")==load(PARENT/"data.json")["panels"]
    rows = np.load(PARENT/"panels.npz")["late"]
    candidates = {}
    for slot in SLOTS:
        result = previous["outcomes"][slot]
        error = result["projection"]
        _,cp = predict(rows,*reference(variant(result["ids"])[0]))
        pay = previous["summary"]["slots"][slot]["price"]
        candidates[slot] = dict(ids=result["ids"],balanced=error["balanced"],pooled=error["pooled"],
                                phase3=error["bucket_mse"][3]**.5,rate=thresholds(rows,cp)["rate"],
                                savings=[pay[k]["percent"] for k in SUITES])
    return dict(candidates=candidates,parent=digest(PAST/"result.json"),lock=digest(LOCK),
                files={k:digest(HERE/k) for k in ("recovery_route.py","island_score.py","round.py")},
                models={k:MODELS[k] for k in ARMS},orders=list(map(list,ORDERS)))


def prompt(config,idx,mode):
    options = dict(zip(IDS,[SLOTS[i] for i in ORDERS[idx]],strict=True))
    header = """Predict which neural chess evaluator is worth one training attempt.
The fixed target is a dense 48-lane integer evaluator. All options tie the
same 16 lanes' inputs across squares of moving non-pawn pieces with a few
exceptions. More exceptions keep more distinctions. Each will be trained
for 20 epochs on the same 262144 positions, 75% distillation of the dense
target, 25% legacy labels; mean of two shuffles. All passed cost constraints.
After training we compare whether a static score reaches beta (a search
cutoff), holding target-model positions and thresholds fixed. Test on new
late histories starting at phase 7-9 (bucket 3); descendant phases vary,
but only positions above phase 6 are tested. Lower disagreement is better.
Reported RMS errors are BEFORE training in centipawns vs dense on 8192
training boards. Balanced weights buckets 3..7 equally, pooled uses actual
training mix, phase3 is bucket 3 alone. Percent time savings are projections,
not observations. They are not part of the ranking.
ID exceptions balanced_RMS pooled_RMS phase3_RMS speed%(ordinary/late/other)"""
    if mode=="windows":
        header += " old_late_disagreement% (BEFORE training, 3766 windows in earlier late searches)"
    lines = [header]
    for name,slot in options.items():
        v = config["candidates"][slot]
        line = (f"{name} {len(v['ids'])} {v['balanced']:.5f} {v['pooled']:.5f} {v['phase3']:.5f} "
                +"/".join(f"{s:.4f}" for s in v["savings"]))
        if mode=="windows":
            line += f" {100*v['rate']:.5f}"
        lines.append(line)
    return "\n".join(lines),options


def jobs():
    return [(a,i,m) for i in range(2) for j,a in enumerate(ARMS)
            for m in (MODE if (i+j)%2==0 else MODE[::-1])]


def issue():
    DATA.mkdir(exist_ok=False)
    config = menu()
    plan = dict(config=config,started=datetime.now(timezone.utc).isoformat(),jobs=jobs(),
                client=subprocess.check_output(["opencode","--version"],text=True).strip())
    save(DATA/"routes.plan",plan)
    def one(job):
        arm,i,m = job
        text,options = prompt(config,i,m)
        reply = generate(arm,text,IDS,TASK)
        row = dict(input=text,ids=options,question=TASK,response=reply)
        save(DATA/f"{arm}-{i}-{m}.json",row)
        print(job,options.get(reply.get("text")),reply["seconds"],reply.get("error",""),flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one,jobs()))
    save(DATA/"seal.json",seal())


def seal():
    plan = load(DATA/"routes.plan")
    cfg = menu()
    assert cfg==plan["config"] and list(map(tuple,plan["jobs"]))==jobs()
    records = {m:{k:[] for k in ("H",*ARMS)} for m in MODE}
    files = {}
    for arm,i,m in jobs():
        path = DATA/f"{arm}-{i}-{m}.json"
        files[path.name] = digest(path)
        r = load(path)
        text,options = prompt(cfg,i,m)
        assert text==r["input"] and options==r["ids"] and r["question"]==TASK
        y = r["response"]
        slot = options.get(y.get("text"))
        if arm in ("D","G2") and slot is None:
            # A failed request has no valid answer for audit.verify_request.
            raw = json.dumps(dict(model=cfg["models"][arm],input=[dict(type="text",text=text)],
                             questions=[dict(name="pick",type="choice",instructions=TASK,
                                             choices=[dict(value=k) for k in IDS])]),ensure_ascii=False)
            assert y["arm"]==arm and y["seconds"]>=0
            assert sha(raw)==y["request_sha"] and len(raw.encode())==y["input_bytes"]
        else:
            verify_request(cfg["models"],arm,y,text,IDS,TASK)
        records[m][arm].append(slot)
        if arm==ARMS[0]:
            key = "rate" if m=="windows" else "balanced"
            records[m]["H"].append(min(options.values(),key=lambda k:cfg["candidates"][k][key]))
    return dict(choices=records,files=files,plan=digest(DATA/"routes.plan"))


def audit():
    verified = seal()
    assert verified==load(DATA/"seal.json")
    return verified


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("use recovery_route.py [issue] with assertions enabled")
    if len(sys.argv)>1:
        issue()
    print(audit()["choices"])
