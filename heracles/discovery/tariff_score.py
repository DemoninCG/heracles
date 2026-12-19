#!/usr/bin/env python3
"""D52. Reconstruct external timing checks and price prediction errors."""
from pathlib import Path
import sys

import echo_score
from tariff import (DATA, HERE, HOME, MODES, SEAL, TEST, Y, Fraction, balance_result,
                    config, digest, echo, load, save)


def compare(prod,strict,mame,s):
    ix = echo.INDICES[s]
    def gain(table,subset=False):
        x,y = (table[arm][s] for arm in ("G","Y"))
        if subset:
            x,y = ([v[i] for i in ix] for v in (x,y))
        return dict(G=sum(x),Y=sum(y),**echo.cross.diff(x,y))
    full,part = gain(prod),gain(prod,True)
    clean,external = gain(strict),gain(mame)
    a,b = clean["percent"]-full["percent"],external["percent"]-part["percent"]
    return dict(production=full,strict=clean,subset=part,mame=external,strict_pp=a,external_pp=b,
                passed=min(clean["percent"],external["percent"])>0 and max(abs(a),abs(b))<=.5)


def errors(prod,table,s,scale,indices):
    actual = [x-y for x,y in zip(table["G"][s],table["Y"][s],strict=True)]
    forecast = {k:[float(Fraction(v["pred"][s][i])) for i in indices]
                for k,v in load(SEAL)["models"].items()}
    forecast["measured"] = [prod["G"][s][i]-prod["Y"][s][i] for i in indices]
    def summary(values):
        diff = [scale*x-y for x,y in zip(values,actual,strict=True)]
        return dict(absolute=sum(map(abs,diff)),bias=sum(diff),errors=diff)
    return {k:summary(v) for k,v in forecast.items()}


def result():
    assert echo_score.result()==load(echo.DATA/"result.json")
    assert balance_result.result()==load(Y/"result.json")
    p,s,m,fit = echo_score.observations()
    p["Y"] = balance_result.observed("Y","jit")
    files = [HERE/"echo_score.py",Path(__file__),SEAL]
    for mode,table in zip(MODES,(s,m),strict=True):
        path = DATA/(mode+".json")
        rec = load(path)
        assert rec["manifest"]==config(mode)
        table["Y"] = echo.decode(rec)
        files.append(path)
    comparisons = {k:compare(p,s,m,k) for k in echo.INDICES}
    # D44 calibrates the elapsed time of both arms and the first minus second increment.
    def pair(table):
        return dict(W=table["G"],G=table["Y"])
    calibration = echo_score.errors(pair(p),pair(m),fit)
    calibration["elapsed"] = {dict(W="G",G="Y")[k[0]]+k[1:]:v
                              for k,v in calibration["elapsed"].items()}
    predictions = dict(strict={k:errors(p,s,k,1,range(96)) for k in TEST},
                       mame={k:errors(p,m,k,fit,echo.INDICES[k]) for k in TEST})
    def beats(ratio,*records):
        def total(model):
            return sum(r[model]["absolute"] for r in records)
        baseline = min(total("elapsed"),total("calls"))
        return total("events")<=ratio*baseline if ratio<1 else total("events")<baseline
    keep = all(beats(.75,r) for r in predictions["strict"].values()) and beats(1,*predictions["mame"].values())
    charges = dict(strict=sum(int(r[3]) for suite in load(DATA/"strict.json")["raw"].values()
                              for r in suite["answers"]),
                   mame=sum(int(r[3]) for _,r in echo.subset()[1]))
    assert charges==load(echo.DATA/"result.json")["counts_per_disk"]
    return dict(evidence={str(p.relative_to(HOME)):digest(p) for p in files},counts=charges,
                comparisons=comparisons,ranking=all(r["passed"] for r in comparisons.values()),
                calibration=calibration,
                frames={k:m["Y"][k] for k in ("delivery","frame_minus_ticks")},
                predictions=predictions,keep_events=keep)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("tariff_score.py [result] with assertions")
    r = result()
    path = DATA/"result.json"
    if sys.argv[1:]:
        save(path,r)
    assert load(path)==r
    for k,v in r["comparisons"].items():
        print(k,v)
    for mode,sets in r["predictions"].items():
        for k,v in sets.items():
            print(mode,k,{name:(round(s["absolute"],3),round(s["bias"],3)) for name,s in v.items()})
    print(r["calibration"],r["frames"])
    print("ranking",r["ranking"],"event model",r["keep_events"],digest(path))
