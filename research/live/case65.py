"""Trace the earlier state that can lose the only draw on development turn 65."""

import argparse
from collections import Counter
import hashlib
import json
import os
import subprocess

import chess.syzygy

from grade import board_after
from live_build import OUT, build
from run import HERE, prefix, read, write
from state import CASES, STATE

EXE = OUT/("detail.exe" if os.name=="nt" else "detail")
TABLES = OUT/"syzygy"
ARCHIVE = HERE/"case65.jsonl.gz"
BITS = "TT eval quiet counter capture continuation pawn sequence".split()
KEYS = ("i end parent iteration ply depth prev alpha beta value ttcut age "
        "hashmove hashdepth hashvalue flag q aux").split()
BASE = 16384


def start(case_id=65):
    c, r = read(CASES)[case_id], read(STATE)[case_id]
    assert c["id"] == r["id"] == case_id
    return c, r, [r["h"][0], r["replies"]["R"]]


def query(c, moves, commands, small=BASE, big=2*BASE):
    text = prefix(c) + f"{small} {big} {' '.join(moves)}\n"
    text += "".join(f"{mask} {budget} {int(trace)}\n" for mask,budget,trace in commands)
    result = subprocess.run([EXE,"--memory"],input=text,stdout=subprocess.PIPE,text=True,check=True)
    opening, *rows = map(json.loads,result.stdout.splitlines())
    for (mask,cap,trace),row in zip(commands,rows,strict=True):
        assert mask==row["mask"] and cap==row["cap"] and trace==("calls" in row)
    return opening, rows


def exact(c, moves):
    # Hash list: https://tablebase.lichess.ovh/tables/standard/sha256
    # Tables: https://tablebase.lichess.ovh/tables/standard/3-4-5-wdl/
    hashes = {s.split()[1]:s.split()[0] for s in (TABLES/"sha256").read_text().splitlines()}
    assert hashes["KBPvKB.rtbw"]=="7d1f4ab59ba9b39491c1478e88d8e23dfbdf1df7b5da70fd6591e57e81b50364"
    for path in TABLES.glob("*.rtbw"):
        assert hashes[path.name]==hashlib.sha256(path.read_bytes()).hexdigest()
    record = {}
    with chess.syzygy.open_tablebase(TABLES) as tb:
        for line in [[], moves, moves+["b3a4"], moves+["b3a4","d3c4"],
                     moves+["b3d1"], moves+["b3d1","h5f7"],moves+["b3d1","h5d1"]]:
            b = board_after(c["past"]+line)
            val = tb.probe_wdl(b)
            outcomes = {}
            for m in list(b.legal_moves):
                b.push(m)
                outcomes[m.uci()] = -tb.probe_wdl(b)
                b.pop()
            assert max(outcomes.values()) == val
            record[" ".join(line)] = dict(fen=b.fen(),wdl=val,children=outcomes)
    return record


def run():
    c,r,moves = start()
    commands = [(mask,BASE,mask in (0,1,252,255)) for mask in range(256)]
    grid = [*range(2048,32769,256),49152,65536,98304,131072,196608,262144,393216,524288]
    commands.extend((mask,cap,False) for mask in (0,255,-1) for cap in grid)
    info,rows = query(c,moves,commands)
    assert info["early"][:4]==r["h"][:4] and info["late"][:4]==r["d"][:4]
    for i in range(8):
        assert rows[(i&3)+(252 if i&4 else 0)]["play"][:4]==r["R"][i][:4]
    for item in rows[256:]:
        if item["cap"]==BASE:
            ix = {0:0,255:7,-1:8}[item["mask"]]
            assert item["play"][:4]==r["R"][ix][:4]
    return [dict(id=c["id"],moves=moves,exact=exact(c,moves),**info), *rows]


def names(mask):
    return "+".join(k for j,k in enumerate(BITS) if mask&(1<<j)) or "empty"


def ranges(grid):
    groups = []
    for cap,label in grid:
        if not groups or groups[-1][0]!=label or groups[-1][-1]+256!=cap:
            groups.append([label,cap,cap])
        else:
            groups[-1][-1]=cap
    return [(m,a,b) for m,a,b in groups]


def report(data):
    info,*rows = data
    label = info["exact"][" ".join(info["moves"])]["children"]
    draws = {m for m,v in label.items() if v==0}
    assert draws == {"b3d1"} and set(label.values()) == {-2,0}
    print("256 mask choices",Counter(r["play"][0] for r in rows[:256]))
    loss = {r["mask"] for r in rows[:256] if r["play"][0] not in draws}
    for group in (loss,{255-k for k in range(256) if k not in loss}):
        minimal = [k for k in sorted(group) if all(k&j != j for j in group if j!=k)]
        print("minimal loss" if group==loss else "minimal repair",*(names(m) for m in minimal))
    for k in (0,1,252,255):
        print("state",k,rows[k]["play"][:4],rows[k]["iterations"][-5:])
    for mask in (0,255,-1):
        grid = [(r["cap"],r["play"][0])for r in rows[256:] if r["mask"]==mask]
        print(mask,"draws",sum(m in draws for _,m in grid),"of",len(grid),
              "miss ranges at tested increments",[(m,a,b)for m,a,b in ranges(grid)if m not in draws])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.run:
        if ARCHIVE.exists():
            p.error("Evidence exists")
        build(EXE)
        write(ARCHIVE,run())
    report(read(ARCHIVE))
