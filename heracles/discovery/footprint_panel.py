#!/usr/bin/env python3
"""D46. Fresh TWIC middlegame histories, two decisions per game."""
from collections import Counter
from pathlib import Path
import random
import sys

import tempo
from tempo import HERE, PILOT, chess, digest, load, old, save

LOCK = PILOT/"footprint.md"
DATA = PILOT/"footprint"
PANEL = DATA/"panel.json"
SEED = 321246
SIZE = 96
CAPS = (65536,102400)
ZIPS = ["5e66c775967bea9512936a554ca97eaff7da6e4c03cc461b788ef39c6840f83b",
        "c4a69317f9ef56541c428d5bc8259062d5e9d58657e8e715dc643d48812e97d5"]


def inputs():
    assert digest(LOCK)=="dac5bbdbb85f9e8fe39e68326c8584ed23b9194ce998c20371bda03cb31699ab"
    prev = PILOT/"split"
    assert digest(prev/"result.json")=="0a48866e21f6bafa9945d825900b7e655e4b7a34361afee61dde851833d9dc09"
    assert load(prev/"result.json")["study"]=="A"
    assert digest(prev/"panel.json")=="1ad7503e73898b8a434202ba1ce0de517bef96af72bc43f7283f1571e71e268d"
    assert digest(tempo.PANEL)=="f14ffd78496cdb0fda4fe2e91a8fe023b04f7cdb7fbf049a2378a741b4130438"
    files = [Path(__file__),LOCK,prev/"result.json",prev/"panel.json",tempo.PANEL,
             HERE/"tempo.py",HERE/"benchmark.py",old.HOME/"trials/decks.py"]
    return {str(p.relative_to(old.HOME)):digest(p) for p in files}


def recent():
    used = {k for s in old.panel()+tempo.panel() for k in old.prefix(s["moves"])[1]}
    for r in load(PILOT/"split/panel.json")["rows"]:
        b = chess.Board()
        for m in r["moves"]:
            b.push_uci(m)
        used.add(old.key(b))
    return used


def positions(moves):
    b = chess.Board()
    for i,m in enumerate(moves,1):
        b.push_uci(m)
        if i==len(moves)-2:
            warm = b.copy()
    return warm,b


def select(paths):
    assert list(map(digest,paths))==ZIPS
    used,hashes = old.exclude()
    assert hashes | {"D29":digest(old.PANEL)}==load(tempo.PANEL)["excluded"]
    used.update(recent())
    n = len(used)
    pool = list(enumerate(old.games(paths)))
    rng = random.Random(SEED)
    rng.shuffle(pool)
    rows,skip = [],Counter()
    for index,game in pool:
        if len(game)<40:
            skip["short"] += 1
            continue
        moves = [m.uci() for m in game[:119]]
        b,ks = old.prefix(moves)
        if len(set(ks))<3 or used.intersection(ks) or b.is_game_over(claim_draw=True):
            skip["opening"] += 1
            continue
        plies = list(range(40,min(120,len(game))+1))
        rng.shuffle(plies)
        for ply in plies:
            line = moves[:ply-1]
            pair = positions(line)
            if any(b.legal_moves.count()<2 or b.is_game_over(claim_draw=True) for b in pair):
                continue
            keys = ks+list(map(old.key,pair))
            if len(set(keys))<5 or used.intersection(keys):
                continue
            used.update(keys)
            rows.append(dict(game=index,keys=keys,ply=ply,moves=line))
            break
        else:
            skip["target"] += 1
        if len(rows)==2*SIZE:
            break
    assert len(rows)==2*SIZE and len(used)==n+10*SIZE,(len(rows),skip)
    return dict(inputs=inputs(),archives=ZIPS,seed=SEED,chess=chess.__version__,games=len(pool),
                excluded=n,skipped=skip,rows=rows)


def panel(which):
    p = load(PANEL)
    assert p["inputs"]==inputs() and p["archives"]==ZIPS and p["seed"]==SEED
    assert p["chess"]==chess.__version__ and len({r["game"] for r in p["rows"]})==2*SIZE
    used = recent()
    for r in p["rows"]:
        moves = r["moves"]
        assert 40<=r["ply"]==len(moves)+1<=120 and 0<=r["game"]<p["games"]
        b,ks = old.prefix(moves)
        pair = positions(moves)
        assert not b.is_game_over(claim_draw=True)
        assert all(b.legal_moves.count()>=2 and not b.is_game_over(claim_draw=True) for b in pair)
        assert ks+list(map(old.key,pair))==r["keys"]
        assert len(set(r["keys"]))==5 and not used.intersection(r["keys"])
        used.update(r["keys"])
    assert which in ("design","transfer") and len(p["rows"])==2*SIZE
    return p["rows"][:SIZE] if which=="design" else p["rows"][SIZE:]


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit("footprint_panel.py TWIC1615_ZIP TWIC1616_ZIP with assertions")
    r = select(list(map(Path,sys.argv[1:])))
    if PANEL.exists():
        assert r==load(PANEL)
    else:
        DATA.mkdir(exist_ok=False)
        save(PANEL,r)
    print(len(panel("design"))+len(panel("transfer")),r["games"],r["excluded"],r["skipped"],digest(PANEL))
