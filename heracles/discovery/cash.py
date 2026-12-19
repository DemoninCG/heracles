#!/usr/bin/env python3
"""D26. Generate stop proposals on one block and seal them before any transfer runs."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations, product
import json
from pathlib import Path
import sys
import time

from audit import verify_request
from cash_data import DATA, LOCK, SIZE, SOFT, digest, load, read, save
from round import MODELS, generate, sha, start

LETTERS = "ABCDEFGHIJ"
WRITERS = DATA/"writers"
JOBS = [["S+","S","single"],["L++","L","pairs"],["S++","S","pairs"],["L+","L","single"]]
NAMES = ("H","G","S+","L+","S++","L++")


def terms(n,width=10):
    for combo in combinations(LETTERS[:width],n):
        for v in product(*[(x,x.lower()) for x in combo]):
            yield "".join(v)


def parse(reply):
    text = reply.get("text","").strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n",1)[-1][:-3]
    try:
        plans = json.loads(text)
    except ValueError:
        return ["",""]
    if type(plans)!=list or len(plans)!=2:
        return ["",""]
    def valid(s):
        if type(s)!=str or not 1<=len(s)<=3 or any(c not in LETTERS+LETTERS.lower() for c in s):
            return ""
        return "".join(sorted(s,key=str.upper)) if len(set(s.upper()))==len(s) else ""
    return list(map(valid,plans))


class Screen:
    def __init__(self,rows):
        self.total = sum(r["work"] for r in rows)
        self.open = {i for i,r in enumerate(rows) if r["bits"] is not None}
        self.rows = rows
        self.mask = {}
        for j,c in enumerate(LETTERS):
            self.mask[c] = {i for i in self.open if rows[i]["bits"][j]}
            self.mask[c.lower()] = self.open-self.mask[c]
        self.always = self.price("*")
        assert self.always["saved"]>0

    def price(self,rule):
        if rule=="*":
            hits = self.open
        elif rule:
            hits = set.intersection(*(self.mask[c] for c in rule))
        else:
            hits = set()
        saved = sum(self.rows[i]["saved"] for i in hits)
        changes = sum(self.rows[i]["change"] for i in hits)
        net = saved-4*SOFT*changes
        return dict(rule=rule,fired=len(hits),saved=saved,changes=changes,net=net,
                    percent=100*saved/self.total,utility=100*net/self.total)

    def report(self,rule):
        r = self.price(rule)
        # Constant independent probability for each poll: same expected work.
        r["random_changes"] = r["saved"]*self.always["changes"]/self.always["saved"]
        r["clears"] = 100*r["saved"]>=4*self.total and 200*r["changes"]<=3*SIZE and r["net"]>0
        return r

    def key(self,rule):
        return -self.price(rule)["net"],len(rule),rule

    def pick(self,rules):
        return min(["",*rules],key=self.key)

    def solve(self,width):
        return self.pick(rule for n in (1,2,3) for rule in terms(n,width))

    def table(self,n):
        lines = []
        for rule in terms(n):
            r = self.price(rule)
            lines.append(f"{rule} {r['fired']} {r['saved']} {r['changes']} {r['net']}")
        return "\n".join(lines)


def prompts(screen):
    msg = f"""Find a cheap stop rule for an iterative deepening chess engine.
On 256 actual legal histories, half with a preceding search, the normal
soft/hard budgets are 102400/204800 counts. The dynamic soft decision is
between iterations and uses stability, winner effort and score trends.
We can stop early at exactly one mid-iteration poll (76800 counts).
If the normal search already ended, no action. If the rule fires, unwind
as usual: submit the last completed winner unless a new root move raised
alpha and reached at least the previous completed score. Keep the existing
salvage logic. The rule can only say stop or keep searching.

Propose TWO rules for high utility on another 256 histories. Maximize net =
counts saved vs normal minus 409600 times the number of different submitted
moves. Want >=4% of normal work saved and <=3 changes in 256. No stopping
gives zero. The higher-net proposal on this first block or no stopping
will be evaluated on the unseen block. Prefer a robust relation to a fluke.
First-block work: {screen.total}, eligible polls: {len(screen.open)}.

Return ONLY a JSON array of two strings. Each is an AND of 1 to 3 DIFFERENT
letters A to J, uppercase = require true, lowercase = require false.
Use a letter at most once per rule. No other syntax.
Facts at the poll from the last COMPLETED iteration:
A winner stable for at least two consecutive increments (winner change,
  aspiration fail-low or >25 cp drop at depth >=3 resets stability)
B stable for at least four
C last winning search spent >=40% of that iteration including retries
D no more than 8 cp worse than preceding depth
E no more than 8 cp worse than prior turn or that score unavailable
Facts from the UNFINISHED iteration:
F latest move to raise alpha is the completed winner
G F and its new value is no worse than the old score minus 8
H a different move is latest to raise alpha (if none, F/G/H all false)
I some non-first root move has already triggered a full-depth verification
  of a reduced scout or full-window re-search after a scout this depth
J some aspiration pass this depth has failed low
F/G/H describe the search's latest root result above alpha, which may
survive a retry or be a lower bound. I/J stay true across retries.
Training rows: rule polls_stopped saved_counts changes net
{screen.table(1)}
"""
    return dict(single=msg,pairs=msg+"Two-letter rows in the same units:\n"+screen.table(2)+"\n")


def issue():
    assert not (DATA/"transfer.json").exists()
    screen = Screen(read("design")[0])
    texts = prompts(screen)
    start(WRITERS,"D26. Single vs joint evidence for stopping rules. See cash.md.",
          dict(prompts={k:sha(v) for k,v in texts.items()},jobs=JOBS))
    for key,text in texts.items():
        (WRITERS/(key+".txt")).write_text(text)
    def ask(job):
        name,arm,key = job
        reply = generate(arm,texts[key])
        save(WRITERS/(name+".json"),reply)
        print(name,reply["seconds"],reply.get("error",parse(reply)),flush=True)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(ask,JOBS))
    save(DATA/"seal.json",seal())


def seal():
    cfg = load(WRITERS/"manifest.json")
    screen = Screen(read("design")[0])
    texts = prompts(screen)
    assert cfg["models"]==MODELS and cfg["inputs"]==dict(prompts={k:sha(v) for k,v in texts.items()},jobs=JOBS)
    for k,v in texts.items():
        assert (WRITERS/(k+".txt")).read_text()==v
    picks = dict(H=screen.solve(5),G=screen.solve(10))
    slots = {}
    for name,arm,key in JOBS:
        reply = load(WRITERS/(name+".json"))
        verify_request(cfg["models"],arm,reply,texts[key])
        slots[name] = parse(reply)
        picks[name] = screen.pick(slots[name])
    nominee = min(NAMES,key=lambda k:screen.key(picks[k]))
    return dict(picks=picks,slots=slots,source=nominee,primary=picks[nominee],
                files={f.name:digest(f) for f in sorted(WRITERS.glob("*.json"))},
                design=digest(DATA/"design.json"),script=digest(Path(__file__)),lock=digest(LOCK))


def audit():
    plan = seal()
    assert plan==load(DATA/"seal.json")
    return plan


def result():
    plan = audit()
    scoring = {}
    for half in ("design","transfer"):
        records,counts = read(half)
        screen = Screen(records)
        scoring[half] = dict(counts=counts,total=screen.total,always=screen.report("*"),none=screen.report(""),
                             nominees={a:screen.report(plan["picks"][a]) for a in NAMES},
                             slots={a:[screen.report(s) for s in v] for a,v in plan["slots"].items()})
    assert sum(v["counts"] for v in scoring.values())<=265000000
    tr = scoring["transfer"]["nominees"]
    keep = all(tr[a+"++"]["utility"]>tr[a+"+"]["utility"] and
               tr[a+"++"]["changes"]<=tr[a+"+"]["changes"] for a in "SL")
    return dict(scores=scoring,primary=plan["primary"],keep_pairs=keep,
                prefer_live=tr["G"]["utility"]>tr["H"]["utility"],
                advance=all(v["nominees"][plan["source"]]["clears"] for v in scoring.values()),
                seal=digest(DATA/"seal.json"),transfer=digest(DATA/"transfer.json"))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    t0 = time.monotonic()
    if sys.argv[1:]==["issue"]:
        issue()
        print("sealed",audit()["picks"])
    elif sys.argv[1:] in ([],["result"]):
        report = result()
        path = DATA/"result.json"
        if len(sys.argv)>1:
            save(path,report)
        else:
            assert report==load(path)
        for half,v in report["scores"].items():
            print(half,v["counts"],"charged",v["total"],"stock")
            for name,row in {"all":v["always"],**v["nominees"]}.items():
                print(name,row["rule"],row["fired"],round(row["percent"],3),row["changes"],
                      round(row["random_changes"],2),round(row["utility"],3),row["clears"])
        print({k:v for k,v in report.items() if k!="scores"})
    else:
        raise SystemExit("use cash.py [issue | result]")
    print(round(time.monotonic()-t0,3),"s")
