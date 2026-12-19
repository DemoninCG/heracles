#!/usr/bin/env python3
"""D19. Fork the legal second probes, debit shared prefixes and freeze nominations."""
from concurrent.futures import ThreadPoolExecutor
import sys

from attacks import DATA, MENU, PILOT, SLOTS, digest, load, save
from choose import ARMS, ORDERS
from round import NOMINATE, PICK, generate, start

ROUTES = DATA/"routes"
MODES = ("parent","restrict")
GOAL = """Optimize the square attack query in a chess search on a 7.83 MHz 68000.
Maximize total ticks saved in the long ordinary workload. Keep exact behavior,
1.5 MiB TT and at least 4096 installed bytes free. Pawn checks precede a
scan of nonpawns. Each list entry first tests its geometry mask for zero;
a candidate (nonzero mask) still has to match the actual piece and a ray
can be blocked. A probe buys a completed implementation including any
follow-up, with nine short searches, 17037 stock ticks; smaller is better.
No revision. The scoring histories are hidden. Possible plan choices:"""


def field():
    reveals = {}
    for slot in MENU:
        b = load(DATA/f"{slot}.json")
        assert b["lock"]==digest(PILOT/"attacks.md") and b["menu"]==digest(PILOT/"attack-menu.json")
        assert b["slot"]==slot and len(b["ticks"])==9 and b["tt"]==1572864 and b["free"]>=4096
        reveals[slot] = (f"Boot, table and short submissions pass. {b['free']} installed bytes free; "
                         f"{sum(b['ticks'])} total ticks.")
    return dict(goal=GOAL,options=MENU,reveals=reveals,orders=list(map(list,ORDERS)),
                arms=ARMS,evidence={k:digest(DATA/(k+".json")) for k in MENU})


def siblings(first,second):
    return {first,second}=={"T","U"}


def ballot(config,arm,order,ask):
    options = dict(zip(("p7","p3","p1","p9"),[list(MENU)[i] for i in ORDERS[order]]))
    calls = []
    intro = [GOAL]+[f"{k}: {MENU[v]}" for k,v in options.items()]

    def cast(paid,legal,final=False):
        state = "\n".join(intro+[f"Probe {k}: "+config["reveals"][options[k]] for k in paid])
        question = NOMINATE if final else PICK
        legal = legal+["STOP"]
        response = ask(arm,state,legal,question)
        calls.append(dict(state=state,question=question,legal=legal,response=response))
        return response.get("text") if response.get("text") in legal else None

    first = cast([],list(options))
    branches = {}
    for mode in (MODES if order==0 else MODES[::-1]):
        if branches and options.get(first) not in ("T","U"):
            branches[mode] = next(iter(branches.values()))
            break
        start_at = len(calls)
        seen,nominee = [],first
        if first in options:
            seen = [first]
            allowed = [k for k in options if k!=first and
                       (mode=="parent" or not siblings(options[first],options[k]))]
            second = cast(seen,allowed)
            if second in options:
                seen.append(second)
            nominee = cast(seen,[k for k in options if k in seen],True) if second else None
        branches[mode] = dict(seen=[options[k] for k in seen],nominee=options.get(nominee),
                              calls=[0,*range(start_at,len(calls))],failed=nominee is None)
    return dict(ids=options,calls=calls,branches=branches)


def controls(mode):
    short = {k:sum(load(DATA/f"{k}.json")["ticks"]) for k in MENU}
    def row(a,b,weight):
        best = min((a,b),key=short.get)
        return dict(seen=[a,b],nominee=best if short[best]<17037 else None,weight=weight)
    def legal(a):
        return [k for k in MENU if k!=a and (mode=="parent" or not siblings(a,k))]
    uniform = [row(a,b,1/(4*len(legal(a)))) for a in MENU for b in legal(a)]
    h = []
    for order in ORDERS:
        ranking = sorted([list(MENU)[i] for i in order],key={"T":0,"U":0,"M":1,"R":2}.get)
        first = ranking[0]
        h.append(row(first,next(k for k in ranking if k in legal(first)),.5))
    return dict(uniform=uniform,H=h)


def seal():
    config = load(ROUTES/"manifest.json")["inputs"]
    assert config==field()
    result = {mode:controls(mode) for mode in MODES}
    for arm in config["arms"]:
        for i in range(2):
            rec = load(ROUTES/f"{arm}-{i}.json")
            answers = iter(rec["calls"])
            def recorded(*args):
                return next(answers)["response"]
            assert ballot(config,arm,i,recorded)==rec and next(answers,None) is None
            for mode,b in rec["branches"].items():
                logs = [rec["calls"][j]["response"] for j in b["calls"]]
                assert all(r["arm"]==arm for r in logs)
                result[mode].setdefault(arm,[]).append(dict(**b,weight=.5,
                    seconds=round(sum(r["seconds"] for r in logs),3),
                    usd=None if any(r.get("usd") is None for r in logs) else sum(r["usd"] for r in logs)))
    return result


def nominate():
    config = field()
    start(ROUTES,"D19. Mask duplicate second probes; paired starts. See attacks.md.",config)
    def one(job):
        arm,i = job
        data = ballot(config,arm,i,generate)
        save(ROUTES/f"{arm}-{i}.json",data)
        print(arm,i,data["branches"],flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one,[(a,i) for i in range(2) for a in ARMS]))
    save(DATA/"seal.json",seal())


def score():
    nominations = load(DATA/"seal.json")
    assert seal()==nominations
    ref = load(PILOT/"ref-jit.json")["ticks"]
    result = {}
    for suite in ("ordinary","late"):
        gain = {None:0}
        for slot in SLOTS:
            b = load(DATA/f"{slot}.json")
            j = load(DATA/f"{slot}-jit.json")
            test = load(DATA/"states.json")["results"][j["name"]]
            assert j["application"]==test["application"]==b["application"]
            assert j["disk"]==b["disk"] and j["resources"]["tt"]==1572864
            assert sum(map(len,j["ticks"].values()))==203
            gain[slot] = sum(ref[suite])-sum(j["ticks"][suite])
        best = max(0,max(gain[k] for k in MENU))
        regret = {}
        for mode,routers in nominations.items():
            regret[mode] = {}
            for who,rows in routers.items():
                assert abs(sum(r["weight"] for r in rows)-1)<1e-9
                value = sum(gain[r["nominee"]]*r["weight"] for r in rows)
                regret[mode][who] = round(best-value,5)
        del gain[None]
        result[suite] = dict(gain=gain,regret=regret)
    print(result)
    return result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if sys.argv[1]=="nominate":
        nominate()
    elif sys.argv[1]=="score":
        record = score()
        path = DATA/"result.json"
        if path.exists():
            assert load(path)==record
        else:
            save(path,record)
    else:
        raise ValueError(sys.argv[1])
