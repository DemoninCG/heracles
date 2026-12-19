#!/usr/bin/env python3
"""Reconstruct the discovery requests locally. No API client or inference calls."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch

import choose
import diversity
import packets
import repair
import review
import transaction
import visibility
from field import HERE, PILOT, digest
from round import sha
from score import load, replay


def sources(manifests):
    # Old scripts evolved. Apply the reverse diffs *only* to temporary
    # copies and require each manifest to match a single coherent stage.
    todo = dict(manifests)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        for f in HERE.glob("*.py"):
            shutil.copyfile(f,path/f.name)
        for stage in (None,"pre-ports","pre-visibility","pre-extension"):
            if stage:
                subprocess.run(["git","apply","--unidiff-zero","-p0",PILOT/(stage+".diff")],
                               cwd=path,check=True)
            for name,config in list(todo.items()):
                if all(digest(path/k)==v for k,v in config["files"].items()):
                    del todo[name]
    assert not todo, list(todo)


def regenerate():
    for case in "AB":
        for view in ("free","near","uses"):
            folder = PILOT/("free" if view=="free" else "assigned")
            assert (folder/f"{case}-{view}.txt").read_text()==packets.packet(case,view)
    for case in "EF":
        for inventory,suffix in enumerate(("survey","inventory")):
            assert (PILOT/"visibility"/f"{case}-{suffix}.txt").read_text()==visibility.text(case,inventory)
    # Rebuild anonymous review inputs, replacing the writer transport.
    def compare(_,prompts,jobs,note):
        for k,s in prompts.items():
            assert (PILOT/"review"/(k+".txt")).read_text()==s
    with tempfile.TemporaryDirectory() as tmp, patch.object(review,"batch",compare):
        review.prepare(PILOT/"assigned",Path(tmp))
        assert load(Path(tmp)/"mapping.json")==load(PILOT/"review/mapping.json")
    assert transaction.packet()==(PILOT/"makers/current.txt").read_text()
    path = PILOT/"distinct"
    for case in "AQ":
        for batch in ("anchors","recovery/anchors","recovery/forks"):
            assert (path/batch/(case+".txt")).read_text()==diversity.packet(case)
        for arm in "SL":
            stem = case+arm
            text = load(path/f"recovery/anchors/{stem}.json")["text"]
            assert (path/f"recovery/forks/{stem}.txt").read_text()==diversity.packet(case,text)
            old, new = [load(path/batch/(stem+".json")) for batch in ("anchors","recovery/anchors")]
            assert old["request_sha"]==new["request_sha"]
            if stem=="QS":
                assert old==new and "error" not in old
            else:
                assert "ModelNotFoundError" in old["error"] and "text" in new


def verify_request(models,arm,log,text,options=None,question=""):
    assert log["arm"]==arm and log["seconds"]>=0
    body = {"model":models[arm]}
    if arm in ("D","G2"):
        body["input"] = [dict(type="text",text=text)]
        body["questions"] = [dict(name="pick",type="choice",instructions=question,
                                  choices=[dict(value=k) for k in options])]
        assert log["text"]==log["answer"]["choice"] and log["text"] in options
    else:
        if options:
            text += "\n"+question+"\nReturn only one of: "+", ".join(options)
        body["prompt"] = text
    raw = json.dumps(body,ensure_ascii=False)
    assert sha(raw)==log["request_sha"] and len(raw.encode())==log["input_bytes"]
    return log


def requests(folder,manifest):
    data = manifest["inputs"]
    models = manifest["models"]
    if "jobs" in data:
        for name,arm,k in data["jobs"]:
            log = load(folder/(name+".json"))
            prompt = (folder/(k+".txt")).read_text()
            assert sha(prompt)==data["prompts"][k]
            yield verify_request(models,arm,log,prompt)
        return
    if "plans" in data:
        arm = data.get("model","D")
        assert json.loads(json.dumps(repair.desk()))==data["rice_bytes"]
        for case in "CD":
            for order in range(2):
                rec = load(folder/f"{case}{order}.json")
                events = [rec["first"]]
                for branch in (("D","D+") if order==0 else ("D+","D")):
                    events.extend([rec[branch]["second"],rec[branch]["final"]])
                answers = iter(events)
                def recorded(model,text,choices,instruction):
                    expected = next(answers)
                    assert expected["state"]==text and expected["legal"]==choices
                    assert expected["question"]==instruction and model==arm
                    return verify_request(models,model,expected["response"],text,choices,instruction)
                with patch.object(repair,"generate",recorded):
                    assert repair.branch(case,order,arm)==rec and next(answers,None) is None
                yield from (e["response"] for e in events)
        return
    if "reveals" in data:
        import attack_route
        assert attack_route.seal()==load(folder.parent/"seal.json")
        for arm in data["arms"]:
            for i in range(2):
                rec = load(folder/f"{arm}-{i}.json")
                for e in rec["calls"]:
                    yield verify_request(models,arm,e["response"],e["state"],e["legal"],e["question"])
        return
    if "menus" in data:
        assert choose.seal(folder)==load(folder/"seal.json")
        assert all(load(PILOT/f"long-{slot}.json")["seal"]==digest(folder/"seal.json")
                   for slot in choose.SLOTS)
    for name,items in data.get("menus",data.get("slates")).items():
        goal = data["goal"] if "menus" in data else data["goals"][name[0]]
        for arm in data.get("arms",["D","L"]):
            for order in range(2):
                rec = load(folder/f"{name}-{arm}{order}.json")
                replay(rec,goal,name,items,order)
                for e in rec["calls"]:
                    yield verify_request(models,arm,e["response"],e["state"],e["legal"],e["question"])


def audit():
    configs = {p.parent:load(p) for p in sorted(PILOT.rglob("manifest.json"))}
    sources(configs)
    regenerate()
    seen, totals = set(), defaultdict(Counter)
    for folder,cfg in configs.items():
        logs = list(requests(folder,cfg))
        for r in logs:
            assert r["started"] not in seen
            seen.add(r["started"])
            totals[r["arm"]].update(calls=1,errors=int("error" in r),input_bytes=r["input_bytes"],
                                    seconds=r["seconds"],usd=r.get("usd") or 0)
        print(folder.relative_to(PILOT),len(logs),sum(r["input_bytes"] for r in logs),
              round(sum(r["seconds"] for r in logs),3),sum("error" in r for r in logs))
    for arm,total in sorted(totals.items()):
        if arm in ("S","L"):
            del total["usd"]
        print(arm,dict(total))
    print("PASS",len(configs),"manifests,",len(seen),"attempts including failures")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    audit()
