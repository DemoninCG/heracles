#!/usr/bin/env python3
"""D32. Check both halves and full programs, score interactions and cross-core transfer."""
from pathlib import Path
import sys

import cross
import edge_result
from joint_build import ARMS, DATA, HOME, LANES, PILOT, assignment, digest, load, pins, save
from joint_check import files, prove
from joint_time import config, inputs
from lane_solve import fetch, price

SUITES = ("ordinary","late","transfer")


def grade(slot,core):
    b = load(DATA/f"{slot}.json")
    a = load(DATA/f"{slot}-audit.json")
    parent = load(PILOT/"edges/Q.json")
    assert b["inputs"]==pins() and b["free"]>=4096 and b["slot"]==slot and b["name"]=="d32-"+slot
    assert b["parent"]==parent["application"] and a["files"]==files()
    assert a["build"]==digest(DATA/f"{slot}.json") and a["ticks_to_tt"]<=2400
    assert all(a[k]==parent[k] for k in ("board","picker","make","partition","cases"))
    assert a["raw"]["ordered_offsets"]==parent["raw"]["ordered_offsets"] and len(a["ticks"])==9
    boot = a["boot"]
    assert boot["tables"]==parent["tables"] and boot["bound"]<=8191 and boot["cells"]==98304
    q = load(PILOT/"edges/Q-audit.json")
    assert all(boot["edge"][k]==q["boot"][k] for k in ("kernel","uses","vectors"))
    if slot=="J":
        assert a["tests"]==q["tests"]
    columns,keys,book = assignment(slot)
    assert columns==b["columns"] and keys==b["keys"]
    body = a["body"]
    assert set(body["programs"])==set(keys)
    if slot=="P":
        assert body["programs"]["Q"]==parent["macro"] and body["bytes"]==482
    else:
        assert body["bytes"]==44+sum(book[k]["bytes"] for k in keys)
    current = load(DATA/f"{slot}-{core}.json")
    info = inputs(slot)
    if core=="jit":
        path = DATA/f"{slot}-handoff.json"
        h = load(path)
        assert h["core"]=="jit" and h["checks"][-1]=="PASS 203 traces against SprintAD"
        assert all(b[k]==h[k] for k in ("name","disk","free","uci","application","header","asm","elf"))
        assert all(h["ticks"][k]==current["ticks"][k] for k in cross.SUITES)
        r = h["resources"]
        assert r["tt"]==1572864 and r["slack"]>=32768 and r["min_heap_free"]>=262144
        info[path.name] = digest(path)
    assert current["inputs"]==info and b["application"]==current["application"] and current["core"]==core
    ticks = current["ticks"]
    assert {k:len(v) for k,v in ticks.items()}=={
        "ordinary":56,"late":96,"transfer":96,"64":17,"1024":17,"16384":17}
    return ticks


def predict(suite,q):
    a = fetch(suite)
    n = load(LANES/"nomination.json")
    def cost(slot):
        cols,keys,_ = assignment(slot)
        return price(a,list(zip(cols[::2],cols[1::2],keys,strict=True)),slot!="P")["clocks"]
    ref = price(a,n["plans"]["Q"],False)["clocks"]
    predicted = {k:100*(ref-cost(k))/(123728*q) for k in ARMS}
    original = load(LANES/"result.json")["suites"][suite]
    assert all(predicted[k]==original[name]["percent"] for k,name in [("J","plus"),("G","G")])
    return predicted


def external(jit):
    base = cross.result()
    assert base==load(cross.DATA/"result.json") and base["ranking"] and base["keep_factor"]
    def read(mode):
        r = load(DATA/f"J-{mode}.json")
        assert r["manifest"]==config(mode)
        return cross.parse(r)
    m,strict = read("mame"),read("strict")
    q = cross.parse(load(cross.DATA/"Q.json"))
    qs = cross.parse(load(cross.DATA/"Q-strict.json"))
    ref = edge_result.scores("Q","jit")
    results = {}
    for s,indices in cross.INDICES.items():
        subset = [jit[s][i] for i in indices]
        def gains(x,y):
            return dict(Q=sum(x),J=sum(y),**edge_result.diff(x,y))
        full = gains(ref[s],jit[s])
        clean = gains(qs[s],strict[s])
        selected = gains([ref[s][i] for i in indices],subset)
        other = gains(q[s],m[s])
        sd = clean["percent"]-full["percent"]
        md = other["percent"]-selected["percent"]
        errors = [sum(abs(x*k-y) for x,y in zip(subset,m[s],strict=True))
                  for k in (1,.95,base["fit"])]
        results[s] = dict(production=full,strict=clean,subset_production=selected,mame=other,
                          strict_pp=sd,external_pp=md,errors=errors,
                          passed=min(clean["percent"],other["percent"])>0 and max(abs(sd),abs(md))<=.5)
    return dict(suites=results,fit=base["fit"],passed=all(x["passed"] for x in results.values()),
                keep_factor=all(x["errors"][2]<min(x["errors"][:2]) for x in results.values()),
                delivery=m["delivery"],frame_minus_ticks=m["frame_minus_ticks"])


def result():
    assert edge_result.result()==load(PILOT/"edges/result.json")
    times = {k:grade(k,"jit") for k in ARMS}
    saved = {k:load(DATA/f"{k}.json") for k in ARMS}
    assert all(saved["P"][k]==saved["J"][k] for k in ("columns","header","uci"))
    assert all(saved["B"][k]==saved["J"][k] for k in ("keys","asm"))
    assert load(DATA/"P-audit.json")["boot"]==load(DATA/"J-audit.json")["boot"]
    assert load(DATA/"B-audit.json")["boot"]["edge"]==load(PILOT/"edges/Q-audit.json")["boot"]
    q = edge_result.scores("Q","jit")
    qi = edge_result.scores("Q","interp")
    ji = grade("J","interp")
    stock = load(PILOT/"ref-jit.json")["ticks"]
    stock["transfer"] = load(PILOT/"package-transfer.json")["runs"]["d03-ref"]["ticks"]
    suites = {}
    for s in SUITES:
        n = sum(q[s])
        model = predict(s,n)
        row = dict(Q=n,SprintAD=sum(stock[s]))
        for k,x in times.items():
            gain = edge_result.diff(q[s],x[s])
            row[k] = dict(ticks=sum(x[s]),vs_Q=gain,vs_stock=edge_result.diff(stock[s],x[s]),
                          predicted=model[k],error_pp=gain["percent"]-model[k])
        interaction = row["P"]["ticks"]+row["B"]["ticks"]-row["J"]["ticks"]-n
        row.update(interaction_ticks=interaction,interaction_pp=100*interaction/n,
                   flags_pp=100*(row["G"]["ticks"]-row["J"]["ticks"])/n,
                   interp=dict(Q=sum(qi[s]),J=sum(ji[s]),vs_Q=edge_result.diff(qi[s],ji[s]),
                               vs_jit=edge_result.diff(times["J"][s],ji[s])))
        suites[s] = row
    speed = all(min(x["J"]["vs_Q"]["percent"],x["interp"]["vs_Q"]["percent"])>=
                (.1 if s=="late" else .5) for s,x in suites.items())
    coordination = all(x["interaction_pp"]>=(0 if s=="late" else .25) for s,x in suites.items())
    flags = all(x["flags_pp"]>=(0 if s=="late" else .1) for s,x in suites.items())
    other = external(times["J"])
    keep = speed and coordination and flags and other["passed"]
    paths = [DATA/f"{k}{suffix}.json" for k in ARMS for suffix in ("","-audit","-handoff","-jit")]
    paths.extend(DATA/f"J-{k}.json" for k in ("interp","strict","mame"))
    paths.extend([Path(__file__),cross.DATA/"result.json",PILOT/"edges/result.json"])
    return dict(evidence={str(f.relative_to(HOME)):digest(f) for f in paths},suites=suites,
                speed=speed,coordination=coordination,keep_flags=flags,external=other,
                retain=keep,development="d32-J" if keep else "d28-Q")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"],["proof"]):
        raise SystemExit("joint_result.py [result|proof] with assertions")
    if sys.argv[1:]==["proof"]:
        for slot in ("G","J"):
            a = load(DATA/f"{slot}-audit.json")
            assert a["files"]==files()
            assert a["proof"]==prove(a["body"]["programs"],assignment(slot)[2])
            print(slot,"PASS",sum(a["proof"].values()))
    else:
        report = result()
        if sys.argv[1:]:
            save(DATA/"result.json",report)
        else:
            assert load(DATA/"result.json")==report
        for name,row in report["suites"].items():
            print(name,{k:row[k]["ticks"] for k in ARMS},"interaction",row["interaction_pp"],
                  "flags",row["flags_pp"],"vs Q",row["J"]["vs_Q"],"interp",row["interp"])
        print({k:v for k,v in report.items() if k not in ("suites","evidence")})
