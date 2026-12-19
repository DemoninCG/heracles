#!/usr/bin/env python3
"""D24. Identical executable vocabulary with or without measured one-edit prices."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys

from islands import DATA, PIECES, load, pins, save
from round import generate, sha, start

JOBS = [["S-base","S","base"],["L-table","L","table"],["S-table","S","table"],["L-base","L","base"]]


def prompts():
    info = load(DATA/"exposure.json")
    assert info["proceed"] and info["inputs"]==pins()
    e = info["projection"]
    msg = f"""You are designing a small neural chess evaluator for a 7.83 MHz Macintosh Plus.
Return TWO distinct plans to improve the same baseline, not prose. The target is
small representation error at a hard execution price; no changes to search.

There are 48 lanes per view (one canonicalized view per side). For 16 of them
input weights intentionally forget moving piece squares so a quiet N, B, R or
Q move can leave BOTH views' last 16 lanes unchanged. Pawns and kings keep
full square information. Bishops keep square color. Roles are tied as exact
negatives so an unshifted subtotal can be shared on a chain of qualifying moves,
even between siblings, first full evaluation paying for later ones. Copying
the 16 lanes instead of recomputing on a synchronized update also saves time.

You may restore some square information by listing EXCEPTION CELLS per piece
type. For each piece, number ranks from its own back rank, r=0..7. File f=0
means a/h, 1 b/g, 2 c/f, 3 d/e. Cell index 4*r+f (0..31). Each listed cell
gets its own input weight per lane, shared between the two reflected squares.
Unlisted cells continue to share one weight. Bishops additionally separate
square color in each class. White and Black share the lists but not weights.
All class weights are re-averaged from the original square-specific integers
and quantized. A link/copy is lost only if a quiet move crosses classes,
i.e. changes cell and one or both cells are listed. A lost link can cost
reuse on later evaluations too. Interactions need not add.

Goal: minimize initial projection RMS vs the original dense evaluator on
8192 boards, equal weighting for each of the five eligible phase buckets
(fewest pieces first). Before exceptions: {e['balanced']:.5f} cp RMS;
per-bucket RMS {', '.join(f'{x**.5:.3f}' for x in e['bucket_mse'][3:])} cp.
Pooled RMS over all boards including lower phases must not rise above
{e['pooled']:.5f} cp. A reduction of at least 5% in the primary RMS earns
a training trial if feasible. Even the best initial proxy is not game strength.

Required modeled whole-search savings vs dense: at least 1% on ordinary
and transfer and no loss late. A plan outside this gets no credit. Initial
traffic with the exception test already paid, no cells yet listed:
workload: eligible quiet pushes / copied perspectives / reused subtotals / saving
"""
    for k,p in info["toll"].items():
        msg += f"{k}: {p['eligible']} / {p['copied']} / {p['hits']} / {p['percent']:.4f}%\n"
    msg += """A hit is worth about 1250 clocks and a copied perspective 224. The
three workloads cost about 86.5 / 116.5 / 92.1 billion clocks respectively.
The price is determined by replay. A plan must list at least one exception.
Submit two plans, both judged. Each plan must be an object with exactly the
four keys "N","B","R","Q". Values are lists of distinct integer cell IDs
0..31 for that piece, [] if none. Return ONLY a JSON array of two such objects.
"""
    table = "\nAdditional measured data for single exceptions on this baseline:\n"
    table += "piece cell   RMS reduction in thousandths of cp (larger is better)   ordinary links broken\n"
    for row in info["single"]:
        p,c = divmod(row["id"],32)
        table += f"{PIECES[p]} {c} {(e['balanced']-row['balanced'])*1000:.3f} {row['broken']}\n"
    return dict(base=msg,table=msg+table)


def issue(folder,jobs):
    texts = prompts()
    start(folder,"D24. Price exception sets. See islands.md.",
          dict(prompts={k:sha(v) for k,v in texts.items()},jobs=jobs))
    for key,text in texts.items():
        (folder/(key+".txt")).write_text(text)
    def ask(job):
        name,arm,key = job
        reply = generate(arm,texts[key])
        save(folder/(name+".json"),reply)
        print(name,reply["seconds"],reply.get("error","ok"),flush=True)
        return "error" in reply
    with ThreadPoolExecutor(2) as pool:
        return [job for job,bad in zip(jobs,pool.map(ask,jobs),strict=True) if bad]


def results():
    texts = prompts()
    replies = {}
    jobs = JOBS
    for name in ("writers","retry"):
        folder = DATA/name
        if not jobs:
            assert not folder.exists()
            break
        inputs = load(folder/"manifest.json")["inputs"]
        assert inputs==dict(prompts={k:sha(v) for k,v in texts.items()},jobs=jobs)
        for key,text in texts.items():
            assert text==(folder/(key+".txt")).read_text()
        for label,arm,_ in jobs:
            reply = load(folder/(label+".json"))
            if label in replies:
                assert "error" in replies[label] and replies[label]["request_sha"]==reply["request_sha"]
            assert reply["arm"]==arm
            replies[label] = reply
        jobs = [job for job in jobs if "error" in replies[job[0]]]
    return replies


def parse(reply):
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError("duplicate field")
        return dict(pairs)
    try:
        text = reply.get("text","").strip()
        if text.startswith("```") and text.endswith("```"):
            text = text.split("\n",1)[-1][:-3]
        answer = json.loads(text,object_pairs_hook=unique)
        if not isinstance(answer,list) or len(answer)!=2:
            raise ValueError("expected two")
    except ValueError:
        return [None,None]
    def plan(a):
        if type(a)!=dict or set(a)!=set(PIECES):
            return None
        ids = []
        for i,piece in enumerate(PIECES):
            cells = a[piece]
            if type(cells)!=list or any(type(c)!=int or not 0<=c<32 for c in cells):
                return None
            ids.extend(i*32+c for c in cells)
        return sorted(ids) if len(set(ids))==len(ids) and ids else None
    return list(map(plan,answer))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("use island_authors.py [issue] with assertions enabled")
    if len(sys.argv)>1:
        failed = issue(DATA/"writers",JOBS)
        if failed:
            issue(DATA/"retry",failed)
    for k,v in results().items():
        print(k,parse(v))
