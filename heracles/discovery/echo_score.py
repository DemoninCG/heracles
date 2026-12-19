#!/usr/bin/env python3
"""D44/b: price the linked gateway, its calibration, and the mailbox fix."""
from pathlib import Path
import sys

import echo_boot
import echo_resume
import joint_time
from echo import (DATA, HERE, HOME, INDICES, PARENT, PILOT, config, cross, decode,
                  digest, load, save, subset, threshold_result)


def observations():
    original = cross.result()
    assert original==load(cross.DATA/"result.json") and original["ranking"] and original["keep_factor"]
    j = PILOT/"joint"
    assert digest(j/"result.json")=="0b83464b5fb1db990d6a9f9ce482cdcc71def2839a3efdbe2b1ae7d28f761a0a"
    old = load(j/"result.json")
    assert old["retain"] and old["external"]["fit"]==original["fit"] and old["external"]["keep_factor"]
    for name in ("J-jit","J-mame","J-strict"):
        f = j/f"{name}.json"
        assert digest(f)==old["evidence"][str(f.relative_to(HOME))]
    assert threshold_result.result()==load(PARENT/"result.json")
    production = dict(R=load(cross.RECORD["R"])["ticks"],J=load(j/"J-jit.json")["ticks"])
    for arm in "WG":
        production[arm] = threshold_result.observed(arm,"jit")
    def results(mode):
        data = {}
        data["R"] = cross.parse(load(cross.DATA/("R.json" if mode=="mame" else "R-strict.json")))
        r = load(j/f"J-{mode}.json")
        assert r["manifest"]==joint_time.config(mode)
        data["J"] = cross.parse(r)
        for arm in "WG":
            if mode=="mame" and arm=="W":
                data[arm] = echo_resume.verify()
            else:
                tag = f"{arm}-{mode}"
                r = load(DATA/f"{tag}.json")
                assert r["manifest"]==config(tag)
                data[arm] = decode(r)
        return data
    return production,results("strict"),results("mame"),original["fit"]


def compare(p,s,m,arm,name):
    def gain(table):
        x,y = table[arm],table["G"]
        return dict(base=sum(x),G=sum(y),**cross.diff(x,y))
    def times(table):
        return {k:table[k][name] for k in (arm,"G")}
    full,clean = gain(times(p)),gain(times(s))
    part = gain({k:[v[i] for i in INDICES[name]] for k,v in times(p).items()})
    other = gain(times(m))
    sd,md = clean["percent"]-full["percent"],other["percent"]-part["percent"]
    return dict(production=full,strict=clean,subset=part,mame=other,strict_pp=sd,external_pp=md,
                passed=min(clean["percent"],other["percent"])>0 and max(abs(sd),abs(md))<=.5)


def errors(p,m,fit):
    absolute,increment = {},{}
    def price(x,y):
        return [sum(abs(k*a-b) for a,b in zip(x,y,strict=True)) for k in (1,.95,fit)]
    for name,indices in INDICES.items():
        x = {a:[p[a][name][i] for i in indices] for a in "WG"}
        y = {a:m[a][name] for a in "WG"}
        for a in "WG":
            absolute[a+"_"+name] = price(x[a],y[a])
        def delta(z):
            return [w-g for w,g in zip(z["W"],z["G"],strict=True)]
        increment[name] = price(delta(x),delta(y))
    total = list(map(sum,zip(*increment.values())))
    return dict(factors=[1,.95,fit],elapsed=absolute,increment=increment,total=total,
                keep_elapsed=all(v[2]<min(v[:2]) for v in absolute.values()),
                keep_increment=2*total[2]<=total[0] and all(v[2]<v[0] for v in increment.values()))


def result():
    p,s,m,fit = observations()
    comparisons = {a:{k:compare(p,s,m,a,k) for k in (INDICES if a=="W" else cross.INDICES)}
                   for a in "WJR"}
    frames = {a:{k:m[a][k] for k in ("delivery","frame_minus_ticks")} for a in "WG"}
    files = [Path(__file__),PILOT/"echo-counts.md",PARENT/"result.json",PILOT/"joint/result.json",cross.DATA/"result.json",
             echo_boot.FAIL,echo_boot.PASSIVE,echo_resume.TARGET,DATA/"G-mame.json",
             DATA/"W-strict.json",DATA/"G-strict.json",HERE/"joint_time.py"]
    counts = sum(int(ans[3]) for _,ans in subset()[1])
    suites = dict(cross.workloads(),transfer=load(PILOT/"package-transfer.json"))
    charges = {s:sum(int(v.split()[-1]) for v in w["host"]) for s,w in suites.items()}
    for arm in "WG":
        groups = load(DATA/f"{arm}-strict.json")["raw"]
        assert charges=={s:sum(int(v[3]) for v in g["answers"]) for s,g in groups.items()}
    strict = sum(charges.values())
    assert (counts,strict)==(13*102400+7*65536+43,14785508+6162060)
    witness = echo_boot.audit()
    locator = (witness["original"][0][0]<witness["complete"][0][0]
               and len(frames["W"]["delivery"])==21)
    return dict(evidence={str(f.relative_to(HOME)):digest(f) for f in files},
                comparisons=comparisons,ranking=all(r["passed"] for c in comparisons.values() for r in c.values()),
                calibration=errors(p,m,fit),frames=frames,keep_locator=locator,
                counts_per_disk=dict(strict=strict,mame=counts))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("use echo_score.py [result] with assertions")
    r = result()
    path = DATA/"result.json"
    if sys.argv[1:]:
        save(path,r)
    else:
        assert r==load(path)
    for a,group in r["comparisons"].items():
        for name,v in group.items():
            print(a,name,v)
    print({k:v for k,v in r.items() if k not in ("evidence","comparisons")},digest(path))
