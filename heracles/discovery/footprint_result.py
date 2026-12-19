#!/usr/bin/env python3
"""D46. Compare the frozen picks with every realized transfer bill."""
from pathlib import Path
import sys

from footprint_data import ARMS, DATA, digest, load, save
from footprint_route import MODES, audit, score


def routes(seal,transfer):
    m = score.metrics(transfer)
    best = max(ARMS,key=lambda a:m[a]["live"])
    regret = {a:m[best]["live"]-m[a]["live"] for a in ARMS}
    picks = seal["design"]["picks"]
    x,y = (picks[k] for k in MODES)
    lead = regret[x]-regret[y]
    r = dict(best=best,regret=regret,uniform=sum(regret.values())/len(regret),
             picks=picks,lead=lead,keep_live=lead>=1 and m[y]["plies"]>=m[x]["plies"])
    if seal["choices"]:
        models,flips,mean = {},{},{}
        for k,v in seal["choices"].items():
            models[k] = {arm:(regret[a]+regret[b])/2 for arm,(a,b) in v.items()}
            flips[k] = {arm:a!=b for arm,(a,b) in v.items()}
            mean[k] = sum(models[k].values())/len(models[k])
        old,new = (models[k] for k in MODES)
        gains = {arm:v-new[arm] for arm,v in old.items()}
        diff = mean["forecast"]-mean["live"]
        r.update(models=models,mean=mean,flips=flips,menu_lead=diff,keep_menu=diff>=.5 and min(gains.values())>=0)
    return r


def gates(block,arm):
    if arm=="G":
        return dict(active=False)
    r = block["arms"][arm]["target"]["live"]
    v = r["last"]
    return dict(active=True,net=v["net"]>=1,median=v["median"]>=0,double=v["double"]>=0,
                grants=r["roots"]>=20,depth=r["plies"]>=-4)


def result():
    sealed = audit()
    first = sealed["design"]
    arm = first["picks"]["live"]
    transfer = score.block("transfer")
    work = first["block"]["work"]+transfer["work"]
    assert work<=323000000
    decision = dict(design=gates(first["block"],arm),transfer=gates(transfer,arm))
    return dict(script=digest(Path(__file__)),seal=digest(DATA/"seal.json"),transfer=transfer,
                counts=work,routes=routes(sealed,transfer),nominee=arm,gates=decision,
                advance=all(all(d.values()) for d in decision.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("footprint_result.py [result] with assertions")
    r = result()
    path = DATA/"result.json"
    if sys.argv[1:]:
        save(path,r)
    else:
        assert r==load(path)
    print(score.metrics(r["transfer"]))
    print({k:v for k,v in r.items() if k!="transfer"},digest(path))
