#!/usr/bin/env python3
"""D57. Replay the frozen forecasts and compare them to same-history guest clocks."""
from fractions import Fraction
from pathlib import Path
import sys
import time

from postage import (BUILD, CONTROL, DATA, HERE, HOME, MODES, SEAL, TEST, config,
                     digest, echo, load, plan, save, verify)
import tariff_score


def gain(y,p):
    assert y and min(y+p)>=0
    return dict(Y=sum(y),P=sum(p),**echo.cross.diff(y,p))


def compare(prod,strict,mame,s):
    ix = echo.INDICES[s]
    def full(table):
        return gain(table["Y"][s],table["P"][s])
    all_cases,clean,external = map(full,(prod,strict,mame))
    part = gain(*[[prod[a][s][i] for i in ix] for a in "YP"])
    a = clean["percent"]-all_cases["percent"]
    b = external["percent"]-part["percent"]
    passed = min(clean["saved"],external["saved"])>0 and max(abs(a),abs(b))<=.10
    return dict(production=all_cases,strict=clean,subset=part,mame=external,
                strict_pp=a,external_pp=b,passed=passed)


def errors(estimated,actual,scale=1):
    def summary(values):
        e = [scale*float(Fraction(v))-t for v,t in zip(values,actual,strict=True)]
        return dict(absolute=sum(map(abs,e)),bias=sum(e),errors=e)
    return {k:summary(v) for k,v in estimated.items()}


def external(seal,prod,records):
    tables,predictions = {},{}
    for mode in MODES:
        table = tables[mode] = dict(Y=echo.decode(load(CONTROL/(mode+".json"))),
                                    P=echo.decode(records[mode]))
        scale = seal["scale"] if mode=="mame" else 1
        sets = predictions[mode] = {}
        for s in TEST:
            ix = echo.INDICES[s] if mode=="mame" else range(96)
            forecast = {k:[m["pred"][s][i] for i in ix] for k,m in seal["models"].items()}
            forecast["measured"] = [prod["Y"][s][i]-prod["P"][s][i] for i in ix]
            actual = [y-p for y,p in zip(table["Y"][s],table["P"][s],strict=True)]
            sets[s] = errors(forecast,actual,scale)
    comparisons = {s:compare(prod,tables["strict"],tables["mame"],s) for s in echo.INDICES}
    def test(rows,strict):
        costs = {k:sum(r[k]["absolute"] for r in rows) for k in ("elapsed","calls","five")}
        base = min(costs["calls"],costs["elapsed"])
        passed = costs["five"]<=.75*base if strict else costs["five"]<base
        return dict(costs,passed=passed)
    gates = {s:test([row],True) for s,row in predictions["strict"].items()}
    gates["mame"] = test(predictions["mame"].values(),False)
    return dict(comparisons=comparisons,ranking=all(v["passed"] for v in comparisons.values()),
                frames={k:tables["mame"]["P"][k] for k in ("delivery","frame_minus_ticks")},
                predictions=predictions,gates=gates,keep_five=all(v["passed"] for v in gates.values()))


def chronological(seal,records):
    jobs = seal["jobs"]
    ticks = {a:verify(records[a]["raw"],jobs) for a in BUILD}
    warm = {a:[t for row in rows for t in row[:-1]] for a,rows in ticks.items()}
    end = {a:[row[-1] for row in rows] for a,rows in ticks.items()}
    assert len(warm["Y"])==876 and len(end["Y"])==128
    models = seal["models"]
    assert models["calls"]["pred"]["dense"]==models["calls"]["pred"]["sparse"]
    coeff, = models["elapsed"]["coef"]
    def endpoints(ix):
        return gain(*[[end[a][i] for i in ix] for a in "YP"])
    halves = []
    for start in (0,64):
        ix = range(start,start+64)
        assert {jobs[i]["index"] for i in ix}==set(range(start//4,start//4+16))
        actual = [end["Y"][i]-end["P"][i] for i in ix]
        forecast = dict(elapsed=[Fraction(coeff)*end["Y"][i] for i in ix],
                        calls=[models["calls"]["pred"]["dense"][i] for i in ix])
        for kind in ("three","five"):
            for mode in ("dense","sparse"):
                forecast[kind+"_"+mode] = [models[kind]["pred"][mode][i] for i in ix]
        cost = errors(forecast,actual)
        cheap = cost["three_sparse"]["absolute"]
        mismatch = [i for i in ix if not seal["same"][i]]
        gates = dict(calls=cheap<=.75*cost["calls"]["absolute"],
                     dense=cheap<=1.10*cost["five_dense"]["absolute"],same=not mismatch)
        sources = {s:endpoints([i for i in ix if jobs[i]["source"]==s]) for s in "RY"}
        assert all(sum(v["signs"])==32 for v in sources.values())
        halves.append(dict(gain=endpoints(ix),sources=sources,errors=cost,
                           mismatch=mismatch,gates=gates,passed=all(gates.values())))
    return dict(warm=gain(warm["Y"],warm["P"]),target=endpoints(range(128)),halves=halves,
                positive=all(v["saved"]>0 for h in halves for v in h["sources"].values()),
                keep_sparse=all(h["passed"] for h in halves))


def result():
    seal = load(SEAL)
    assert seal==plan()
    control = load(CONTROL/"result.json")
    assert tariff_score.result()==control
    prod = {a:load(folder/f"{a}-jit.json")["ticks"] for a,folder in BUILD.items()}
    files = [Path(__file__),HERE/"tariff_score.py",SEAL]
    records = {}
    for mode in (*MODES,*BUILD):
        path = DATA/(mode+".json")
        files.append(path)
        r = records[mode] = load(path)
        assert r["manifest"]==config(mode) and r["seconds"]>0
        if mode in MODES:
            prior = CONTROL/(mode+".json")
            files.append(prior)
            cfg = load(prior)["manifest"]
            assert all(r["manifest"][k]==cfg[k] for k in ("rom","executable","indices","layout"))
    counts = dict(strict=sum(int(v[3]) for suite in records["strict"]["raw"].values()
                             for v in suite["answers"]),mame=sum(int(v[3]) for _,v in echo.subset()[1]))
    assert counts==control["counts"]==dict(strict=20947568,mame=1789995)
    for a in BUILD:
        counts[a] = sum(row[3] for job in records[a]["raw"] for row in job["answers"])
    assert counts["Y"]==counts["P"]==100425351
    return dict(evidence={str(p.relative_to(HOME)):digest(p) for p in files},counts=counts,
                **external(seal,prod,records),history=chronological(seal,records))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("postage_score.py [result] with assertions")
    t = time.monotonic()
    r = result()
    path = DATA/"result.json"
    if sys.argv[1:]:
        save(path,r)
    assert load(path)==r
    for k,v in r["comparisons"].items():
        print(k,v)
    def report(label,values):
        print(label,{k:(round(v["absolute"],3),round(v["bias"],3)) for k,v in values.items()})
    for mode,rows in r["predictions"].items():
        for s,values in rows.items():
            report(mode+" "+s,values)
    h = r["history"]
    print("warm",h["warm"],"target",h["target"])
    for i,v in enumerate(h["halves"]):
        print({k:s for k,s in v.items() if k!="errors"})
        report("half "+str(i+1),v["errors"])
    print("ranking",r["ranking"],"five",r["keep_five"],"positive",h["positive"],
          "sparse",h["keep_sparse"],digest(path),round(time.monotonic()-t,3),"s")
