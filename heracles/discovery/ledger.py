#!/usr/bin/env python3
"""Reconcile the printed cost ledger and object digests against the archive, offline."""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PILOT = HERE/"pilot"
BUILDS = HERE.parent/"build/push"
MODELS = {"D":"Jev 1.13 Free","G2":"Gemini Decision 2","L":"GPT-6.3 Astra","S":"GPT-6.2 Sol"}


def requests(obj):
    if isinstance(obj,list):
        for item in obj:
            yield from requests(item)
    elif isinstance(obj,dict):
        if "request_sha" in obj:
            yield obj
        else:
            for item in obj.values():
                yield from requests(item)


def archive():
    # Count attempts, not distinct prompts. A repeated prompt can be a
    # paid retry. Only D14b's copied QS success shares a request start.
    hashes = set()
    logs = {}
    copies = []
    for f in sorted(PILOT.rglob("*")):
        if not f.is_file():
            continue
        raw = f.read_bytes()
        hashes.add(sha256(raw).hexdigest())
        if f.suffix!=".json" or b'"request_sha"' not in raw:
            continue
        for r in requests(json.loads(raw,parse_float=Decimal)):
            path = str(f.relative_to(PILOT))
            original,first = logs.setdefault(r["started"],(r,path))
            assert r==original and r["arm"] in MODELS and r["seconds"]>=0
            if original is not r:
                copies.append((first,path))
    assert copies==[("distinct/anchors/QS.json","distinct/recovery/anchors/QS.json")]
    return hashes,[r for r,_ in logs.values()]


def costs(logs):
    text = (HERE/"README.md").read_text().split("## Cost ledger\n")[1]
    def columns(rows):
        return (len(rows),sum("error" in r for r in rows),
                sum(r["input_bytes"] for r in rows),sum(r["seconds"] for r in rows))
    for arm,label in MODELS.items():
        group = [r for r in logs if r["arm"]==arm]
        calls,errors,size,seconds = columns(group)
        usd = [r["usd"] for r in group if r.get("usd") is not None]
        amount = format(sum(usd,Decimal(0)).normalize(),"f") if usd else "unavailable"
        line = f"| {label} | {calls} ({errors}) | {size:,} | {seconds:,.3f} | {amount} |"
        assert line in text.splitlines(),line
    n,e,b,s = columns(logs)
    total = f"Total: {n} attempts including {e} errors, {b:,} serialized input bytes, {s:,.3f} summed seconds."
    assert total in " ".join(text.split()),total
    print(total)


def objects(hashes,builds):
    doc = (HERE/"reproduce.md").read_text()
    table = doc.split("| Identity | SHA-256 of the actual tested object |\n|---|---|\n")[1].split("\n\n")[0]
    figures = {}
    for row in table.splitlines():
        label,h = re.fullmatch(r"\| (.+) \| `([0-9a-f]{64})` \|",row).groups()
        assert label not in figures
        figures[label] = h
    # These objects are machine-local. A rebuild can have new HFS dates.
    local = {"D03 SprintAD boot disk":("d03-ref","mac.dsk"),"D29 benchmark S disk":("S","mac.dsk"),
             "D32 J header":("d32-J","heracles/engine/nnue_data.h"),
             "D56 P source manifest":("d56-P","manifest.json"),
             "D63 D source manifest":("d63-D","manifest.json")}
    for label,folder in (("D16","d16-all"),("D21 CA","d21-CA"),("D28 Q","d28-Q"),("D32 J","d32-J"),
                         ("D37 P","d37-P"),("D40 G","d40-G"),("D49 Y","d49-Y"),("D56 P","d56-P"),
                         ("D63 D","d63-D")):
        extra = " (test fixture)" if folder=="d21-CA" else ""
        local[label+" application"+extra] = (folder,None)
        local[label+" boot disk"] = (folder,"mac.dsk")
    assert local.keys()<=figures.keys()
    for label,h in figures.items():
        if label not in local:
            assert h in hashes,label
    print("Matched",len(figures)-len(local),"archived objects.")
    if builds:
        sys.path.insert(0,str(HERE.parent/"trials"))
        from handoff import application
        for label,(folder,file) in local.items():
            src = BUILDS/folder
            actual = sha256((src/file).read_bytes()).hexdigest() if file else application(src)
            assert actual==figures[label],label
        print("Matched",len(local),"original build objects.")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["--builds"]):
        raise SystemExit("ledger.py [--builds] with assertions")
    hashes,logs = archive()
    costs(logs)
    objects(hashes,bool(sys.argv[1:]))
