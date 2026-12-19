"""R10. Fixed-information text/choice calls; store the exact inputs first."""
from datetime import datetime, timezone
import json
import subprocess as sp
import sys

from base import ROOT, OUT, digest, lab, load, save
from round import MODELS, generate

FACTS={
    "push":"C(B), boundaries 0,1,64",
    "pull":"-C(A), boundaries 0,1,64",
    "gain":"C(B)-C(A), boundaries 8,32,128",
    "near":"minus (H(A)-H(B)), boundaries -127,-15,0",
    "edge":"4*(C(B)-C(A))-(H(A)-H(B)), boundaries 16,64,256",
    "weight":"how easily B beats A: count strict wins with weights 2,1,1/2 instead of 4",
    "old":"H(A), boundaries 0,16,128",
    "new":"H(B), boundaries 0,16,128",
    "depth":"effective remaining depth 1/2/3/4-6",
    "tried":"number legal already searched 0/1/2/3+",
    "lack":"beta minus static estimate, boundaries -24,24,96 centipawns",
    "trend":"2*(improving static estimate from two plies ago) + (cached move exists)",
    "pawns":"2*(A moves a pawn) + (B moves a pawn)",
    "phase":"nonpawn material phase 0..24, boundaries 6,12,18",
}
PLANES=[["push","pull"],["gain","near"],["push","near"],["pull","near"],["edge","weight"]]
INTRO="""Chess engine on a slow 68000. At a non-check null-window search
node, after earlier stages (cached move, captures, killers, countermove,
special quiets), A is the first ordinary quiet by butterfly history H.
C is history conditioned on previous piece/destination and reply piece/
destination. Quiet cutoffs earn positive history and tried losers earn
negative history. Unseen C=0. A different quiet B wins strictly by H+4*C.
Swapping A and B's slots leaves H unchanged for pruning and reductions.
Order still matters for late reductions, pruning, cutoffs and future state.
Decide whether to exchange. Training rewards fewer counts and agreement
on whether a cutoff exists with a replay disabling local move-loop
pruning and reductions. Root move and game strength are not the labels.
Learn rank[x,y] > threshold[u,v]; both tables 4x4 with entries 0..3.
Rank nondecreasing on each axis, thresholds arbitrary. Four distinct
inputs. Boundaries inclusive in higher bin. Names:
"""+"\n".join(f"{k}: {v}" for k,v in FACTS.items())
PROMPT=INTRO+"""
Choose one evidence pair x,y from this list in its stated order:
"""+json.dumps(PLANES)+"""
Choose two other distinct names u,v to set the context threshold.
Return ONLY a JSON object with "features" (array of four names x,y,u,v)
and "why" (one sentence predicting a benefit and a risk). Select only
the wiring. Both tables will be optimized automatically."""


def run(name,jobs):
    folder=OUT/name
    folder.mkdir(exist_ok=False,parents=True)
    files=[ROOT/"R10.md",ROOT/"fit.md",ROOT/"ask.py",lab.HERE.parent/"discovery/round.py"]
    save(folder/"plan.json",dict(jobs=jobs,models=MODELS,time=datetime.now(timezone.utc).isoformat(),
         client=sp.check_output(["opencode","--version"],text=True).strip(),
         files={p.name:digest(p) for p in files}))
    for k,job in jobs.items():
        r=generate(**job)
        save(folder/(k+".json"),r)
        print(k,r.get("text",r.get("error")),flush=True)


def authors():
    for k in ("S","L"):
        r=load(OUT/"writers"/(k+".json"))
        try:
            f=json.loads(r["text"].strip().removeprefix("```json").removesuffix("```"))["features"]
            if f[:2] in PLANES and len(set(f))==len(f)==4 and set(f)<=FACTS.keys():
                yield k,f
        except (KeyError,ValueError,TypeError):
            continue


if __name__=="__main__":
    assert sys.argv[1:]==["writers"]
    run("writers",{k:dict(arm=k,text=PROMPT) for k in ("S","L")})
