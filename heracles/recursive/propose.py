"""One-shot text generation and decision routing. Archive before parsing."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import subprocess as sp
import sys

from lab import DATA, HERE, digest, load, save
from round import MODELS, generate, sha

PROMPT = """Propose one tiny learned chess computation on the 7.83 MHz Macintosh Plus.
This is an executable architecture search. Output ONLY JSON:
{"features":["a","b","c"],"why":"one sentence predicting a failure and remedy"}
Replace a,b,c with THREE DISTINCT allowed signal names. A 64-byte inner
table combines the first two three-bit inputs into a learned 3-bit code.
A second 64-byte table combines this code and the third input to change
the side-to-move evaluation by one of -48,-16,-4,0,4,16,48 cp. Both tables
are fitted automatically; choose the wiring, not the parameters.

Training: 21220 neural computations responsible for a submitted search
score (usually quiescent leaves). Each possible single-site intervention
was actually replayed in a warm 1536-count search. 5830 moves could be
changed. Fit by consequences for root move utility (symmetric Stockfish
d10 child WDL change), regularized toward no edit. Deploy on ALL fresh
evaluations with phase >6 and test on other openings. Aim for recurring
actionable errors, not best fit. No search-only context at inference.

All inputs clipped to 0..7. Names are case sensitive. Allowed:
phase = material phase bucket (3..7), eval = 4+floor(score/64),
abs = floor(abs(score)/32), mat = 4+floor(material advantage/64),
pos = 4+floor((score-material)/32). Score and material in centipawns.
oursPawns, theirsPawns, oursPieces, theirsPieces = counts (Pieces excludes
king and pawns). oursFile, theirsFile = king file folded to 0..3 from edge.
oursRank, theirsRank = king rank relative to own back rank (0 there).
oursShield, theirsShield = 3-bit mask of friendly pawns one rank ahead of
king on same and adjacent files, expensive. 'ours' = leaf side to move.
q0 through q47 and q48 through q95 = 48 pretrained piece-square projections
from our and their perspective respectively, divided by 8 and clipped.
The same lane in the two views is offset by 48. Most active lane pairs
include 12/60,32/80,18/66,42/90,28/76. No individual lane semantics known.
"""
FOCUS = {"general":"Choose the strongest plausible general design.",
         "latent":"At least one feature MUST be a q lane. Seek a non-obvious interaction."}
IDS = ["r7","r2","r9","r5","r4","r1","r6","r8"]
TASK = ("Choose the ID most likely to have the largest net change in root-side "
        "utility on other openings under full-search use. Pick one.")


def run(name, jobs):
    dest = DATA/name
    dest.mkdir(exist_ok=False,parents=True)
    save(dest/"plan.json",dict(time=datetime.now(timezone.utc).isoformat(),jobs=jobs,
         client=sp.check_output(["opencode","--version"],text=True).strip(),models=MODELS,
         files={p.name:digest(p) for p in (HERE/"propose.py",HERE.parent/"discovery/round.py",HERE/"R02.md")}))
    def one(key):
        j=jobs[key]
        r=generate(j["arm"],j["prompt"],j.get("choices"),j.get("task",""))
        save(dest/(key+".json"),r)
        print(key,r.get("text",r.get("error")),flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one,jobs))


def records(name):
    dest = DATA/name
    plan = load(dest/"plan.json")
    for key,j in plan["jobs"].items():
        r = load(dest/(key+".json"))
        a = j["arm"]
        body = dict(model=plan["models"][a])
        if a in ("D","G2"):
            body.update(input=[dict(type="text",text=j["prompt"])],questions=[
                dict(name="pick",type="choice",instructions=j["task"],choices=[dict(value=k) for k in j["choices"]])])
            if "answer" in r:
                assert r["text"]==r["answer"]["choice"]
        else:
            body["prompt"]=j["prompt"]
            if "choices" in j:
                body["prompt"]+="\n"+j["task"]+"\nReturn only one of: "+", ".join(j["choices"])
        raw=json.dumps(body,ensure_ascii=False)
        assert r["arm"]==a and r["input_bytes"]==len(raw.encode()) and r["request_sha"]==sha(raw)
        yield key,j,r


def authors():
    from signals import VOCAB, Q
    for key,j,r in records("authors"):
        try:
            t=r["text"].strip().removeprefix("```json").removesuffix("```")
            f=json.loads(t)["features"]
            assert len(set(f))==len(f)==3 and set(f)<=set(VOCAB)
            assert j["focus"]!="latent" or set(f)&set(Q)
        except (ValueError,AssertionError,KeyError,TypeError):
            continue
        yield key,f


def routes():
    menu = load(DATA/"models.json")["menu"]
    assert len(menu)==len(IDS)
    intro = """A small chess engine fits 2-table neural corrections to warm search
replays on 640 training openings. Features choose a cell of an inner 8x8 table;
that code and the third feature index the outer 8x8 correction table. Root
utility is expected game score estimated by cleared Stockfish depth-10 on each
submitted child. We have one-site interventions on individual neural writes
that backed up to a submitted score. Most are quiescence leaves. Only a quarter
of them affect the move. Real deployment applies corrections at EVERY fresh
neural write. Search is 1536 counts in both arms. 'ours' is leaf side to
move. q are unnamed pretrained neural lanes. Eval is score, pos subtracts
material, abs is magnitude. Training gains in percentage points averaged over
all traceable cases for single-site use, with raw WDL prices. Fold is the
same on four held-out parts of training, refitting numerical parameters but
not structure. Also shown: percentage of sites edited, mean absolute shift
in cp. No speed term in this test. Beware overfit and correlated edits.
ID inputs train fold edit% meanAbsCp"""
    jobs={}
    for i,order in enumerate((list(menu),list(menu)[::-1])):
        ids=dict(zip(IDS,order,strict=True))
        lines=[intro]
        for k,v in ids.items():
            m=menu[v]
            lines.append(k+" "+",".join(m["features"])+" "+" ".join(
                f"{m[col]:.5f}" for col in ("train","fold","edit","size")))
        for a in ("D","G2","L"):
            jobs[f"{a}-{i}"]=dict(arm=a,ids=ids,prompt="\n".join(lines),choices=IDS,task=TASK)
    run("routes",jobs)


if __name__=="__main__":
    if sys.argv[1]=="authors":
        run("authors",{f"{a}-{k}":dict(arm=a,prompt=PROMPT+v,focus=k)
                       for k,v in FOCUS.items() for a in ("S","L")})
    else:
        routes()
