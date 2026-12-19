#!/usr/bin/env python3
"""D36. Pack the second-level signed pointer table; freeze a small author task."""
from functools import lru_cache
import json
import random
import sys
import time

import numpy as np
from audit import verify_request
from edge_data import HERE, PILOT, TYPES, digest, domain, load, save
from edge_write import JOBS
from round import MODELS, batch, sha

LOCK = PILOT/"loom.md"
DATA = PILOT/"loom"
WRITERS = DATA/"writers"
PROGRAMS = ("G","G2","SF","LF","Splus","Lplus")
LARGE = "QRBNKP -N +T"
RELATED = "QRBNKP +T -D -N"


@lru_cache
def rows():
    ok = domain()
    sets = {}
    for kind,letter in enumerate(TYPES,1):
        for f in range(128):
            if ok[kind,f].any():
                sets[letter,f] = list(map(int,np.flatnonzero(ok[kind,f])))
    masks = {k:sum(1<<t for t in ts) for k,ts in sets.items()}
    info = {}
    for k,ts in sets.items():
        r,f = divmod(k[1],16)
        info[k] = dict(N=len(ts),L=ts[0],H=ts[-1],S=ts[-1]-ts[0]+1,
                       R=r,F=f,Y=min(r,7-r),X=min(f,7-f),
                       C=sum(bool(masks[k]&other) for other in masks.values())-1,
                       D=len({t-u for u in ts for t in ts if t>u}))
    assert len(sets)==360 and sum(map(len,sets.values()))==3786
    return sets,masks,info


def order(program):
    sets,_,info = rows()
    if program=="random":
        items = list(sets)
        random.Random(321236).shuffle(items)
        return items
    types,*keys = program.split()
    def key(k):
        v = dict(T=types.index(k[0]),**info[k])
        return [v[c] if sign=="+" else -v[c] for sign,c in keys]+[k[1]]
    return sorted(sets,key=key)


def place(program,omit=None):
    sets,masks,_ = rows()
    occupied = 0
    offsets = [-1]*384
    for k in order(program):
        if k[0]==omit:
            continue
        # Set bit i if any target t would overlap an occupied cell i+t.
        blocked = 0
        for t in sets[k]:
            blocked |= occupied>>t
        i = (blocked^(blocked+1)).bit_length()-1
        new = masks[k]<<i
        assert not occupied&new
        occupied |= new
        r,f = divmod(k[1],16)
        offsets[64*TYPES.index(k[0])+8*r+f] = i
    width = max(offsets)+120
    assert occupied.bit_length()<=width<32768
    return dict(program=program,width=width,bytes=196608-8*width,
                live=occupied.bit_count(),offsets=offsets)


def price(program):
    if not program:
        return dict(program=None,width=None,bytes=0)
    r = place(program)
    return {k:r[k] for k in ("program","width","bytes")}


def inventory():
    assert digest(LOCK)=="2f92814b7c280f09dff2c7dabdc2d841f81dcb0fdfbd52a2488fac3aedbe40ad"
    assert digest(PILOT/"bridge/result.json")=="66d3bee23c9e504962d6cbba65425d16f2d9585d3f5d78735e0b2457c15c9a55"
    assert digest(PILOT/"joint/result.json")=="0b83464b5fb1db990d6a9f9ce482cdcc71def2839a3efdbe2b1ae7d28f761a0a"
    assert load(PILOT/"bridge/result.json")["wide"]
    inc = place(LARGE)
    groups = {}
    for c in TYPES:
        sub = place(LARGE,omit=c)
        n = sum(k[0]==c for k in rows()[0])
        groups[c] = dict(rows=n,live=inc["live"]-sub["live"],removed_width=sub["width"],
                         marginal=inc["width"]-sub["width"])
    return dict(incumbent=price(LARGE),groups=groups,
                files={str(p.relative_to(HERE)):digest(p) for p in (LOCK,HERE/"loom.py",HERE/"edge_data.py",
                       HERE/"edge_write.py",HERE/"round.py",HERE/"audit.py",PILOT/"bridge/result.json",
                       PILOT/"joint/result.json")})


def prompts(d):
    g = d["incumbent"]
    base = f"""Choose ONE row order for a Macintosh chess cache. No tools.
Minimize width of a first-fit packing. Use only white pieces on an empty
board, type order P pawn N knight B bishop R rook Q queen K king. Origin
and target numbers are 16*rank+file, both coordinates 0..7. All ordinary
attacks up to board edges, including king steps, no castles. For P include
push, both diagonals and starting double from rank 1; require BOTH ranks in
1..6. Omit empty rows. Each row is one type and one origin. Initially all
cells free. In sorted order choose smallest integer i>=0 such that all
i+target cells for that row are free, mark just them, never move earlier
rows. Width = 120 + max i. Each unit costs 8 bytes across both colors.
Sort ALL rows lexicographically by 1 to 5 signed keys, then increasing
origin number. '+' increasing, '-' decreasing. No repeated letter.
Include +T exactly once, at ANY priority. T indexes your type permutation.
N number of targets, S max target minus min target plus one, L min target,
H max target, R origin rank, F origin file, Y min(R,7-R), X min(F,7-F),
C number of other rows sharing any target before shifting, D number of
distinct positive differences of two targets in this row.
Type: rows live_cells
"""+"\n".join(f"{k}: {v['rows']} {v['live']}" for k,v in d["groups"].items())
    base += f"""
Reference program {g['program']} gives width {g['width']} and saves
{g['bytes']} bytes (196608 - 8*width). Find a better program."""
    extra = """
Repacking reference without one type at a time:
omitted_type: removed_cells width_without_type width_full_minus_width_without
"""+"\n".join(f"{k}: {v['live']} {v['removed_width']} {v['marginal']}" for k,v in d["groups"].items())
    end = """
Return ONLY strict JSON with exactly two fields "types" (permutation
string of PNBRQK) and "keys" (array of signed two-character strings).
Use ASCII + and -. No prose, extra fields or markdown."""
    return dict(F=base+end,plus=base+extra+end)


def decode(text):
    def obj(pairs):
        if len(pairs)!=len(dict(pairs)):
            raise ValueError("duplicate field")
        return dict(pairs)
    try:
        d = json.loads(text,object_pairs_hook=obj)
    except (ValueError,RecursionError):
        return None
    if not isinstance(d,dict) or set(d)!={"types","keys"}:
        return None
    t,keys = d["types"],d["keys"]
    if not isinstance(t,str) or sorted(t)!=sorted(TYPES):
        return None
    if not isinstance(keys,list) or not 1<=len(keys)<=5 or "+T" not in keys:
        return None
    if not all(isinstance(k,str) and len(k)==2 and k[0] in "+-" and
               k[1] in "TNSLHRFYXCD" for k in keys):
        return None
    if len({k[1] for k in keys})!=len(keys):
        return None
    return " ".join([t,*keys])


def authors():
    d = inventory()
    assert d==load(DATA/"inputs.json")
    texts = prompts(d)
    m = load(WRITERS/"manifest.json")
    assert m["models"]==MODELS and m["inputs"]["jobs"]==[list(j) for j in JOBS]
    assert m["inputs"]["prompts"]=={k:sha(t) for k,t in texts.items()}
    for p in ("loom.py","edge_data.py","round.py","audit.py","edge_write.py"):
        assert digest(HERE/p)==m["files"][p]
    out = {"G":LARGE,"G2":RELATED}
    for name,arm,k in JOBS:
        assert texts[k]==(WRITERS/(k+".txt")).read_text()
        r = verify_request(MODELS,arm,load(WRITERS/(name+".json")),texts[k])
        out[name] = None if "error" in r else decode(r["text"])
    return {k:out[k] for k in PROGRAMS}


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["issue"]):
        raise SystemExit("use loom.py [issue] with assertions")
    if sys.argv[1:]:
        d = inventory()
        DATA.mkdir(exist_ok=False)
        save(DATA/"inputs.json",d)
        t0 = time.monotonic()
        try:
            batch(WRITERS,prompts(d),JOBS,"D36. Price one order with or without leave-one-type-out costs.")
        finally:
            print(round(time.monotonic()-t0,3),"s")
    print(authors())
