"""M5: price the two actually played moves at each historical first fork."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
import time

import chess
import chess.engine

from arena import ENGINES, grade, native, opening_key
from games import HERE, digest, load, players, preflight, save

ROOT = HERE.parents[2]
RUNS = ("price", "host-a", "host-d", "host-ad", "host-adp",
        "select-fe", "select-ad", "increment")


def extract(matches):
    rows, children, caps = [], set(), []
    for name in RUNS:
        ref = matches[name]
        if ref["deck"] == "mac":
            assert not ref["divergent_sides"]
        files = [(ROOT/"build/push/pairs"/name/f"{i:04d}.json").read_bytes()
                 for i in range(ref["pairs"])]
        assert hashlib.sha256(b"".join(files)).hexdigest() == ref["games_sha256"]
        for i, pair in enumerate(map(json.loads, files)):
            start = pair["prefix"]
            games = sorted(pair["games"], key=lambda g: g["white"])
            assert i == pair["idx"] and len(start) == 10
            assert [g["white"] for g in games] == [0, 1]
            assert sum(g["score"] for g in games)/2 == pair["y"] == int(ref["quarters"][i])/4
            for g in games:
                if g["end"] == "CAP":
                    assert g["score"] == .5
                    caps.append([name, i, g["white"]])
            b = chess.Board()
            for m in start[:6]:
                assert b.push_uci(m)
            assert opening_key(b) == pair["cluster"]
            moves = [[t["move"] for t in g["turns"]] for g in games]
            d = 2*pair["y"]-1
            for j, (white, black) in enumerate(zip(*moves)):
                if white == black:
                    continue
                # Leg 0 has player zero as White. Reverse the children on Black's turn.
                seat = j % 2
                a, b = (white, black) if not seat else (black, white)
                assert games[seat]["score"] - (1-games[1-seat]["score"]) == d
                assert moves[seat][j] == a and moves[1-seat][j] == b
                prefix = " ".join(start+moves[0][:j])
                children.update((prefix+" "+a, prefix+" "+b))
                rows.append([name, i, pair["cluster"], d, prefix, a, b])
                break
            else:
                assert moves[0] == moves[1] and d == 0
                rows.append([name, i, pair["cluster"], d, None, None, None])
    assert len(rows) == 832 and len(caps) == 6
    return rows, sorted(children), caps


def run(path):
    assert not path.exists()
    pins = preflight("M5.md")
    source = ROOT/"trials/golden/matches.json"
    for f in (source, Path(__file__), HERE/"arena.py", HERE.parent/"collect.py", ENGINES["pat"]):
        pins[f.name] = digest(f)
    assert pins[source.name] == "1685fb448c5f98aa1d417a92641c1d3de918c8ea23e626d50f7d9cc8b07a5d2b"
    meta = load(source)
    assert digest(ENGINES["pat"]) == meta["teachers"]["versions"]["pat"]
    rows, tasks, caps = extract(meta["matches"])
    print(len(rows), "pairs,", len(tasks), "children per judge", flush=True)
    tic = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        seat = players(Path(tmp))[0]
        own = {m: native(seat, m) for m in tasks}
    seconds = {"native_with_build": round(time.monotonic()-tic, 2)}
    tic = time.monotonic()
    with chess.engine.SimpleEngine.popen_uci(str(ENGINES["pat"]), timeout=300) as engine:
        engine.configure({"Threads": 1, "Hash": 8})
        pat = {m: grade(engine, m, "pat", 12) for m in tasks}
    seconds["pat"] = round(time.monotonic()-tic, 2)
    save(path, dict(pins=pins, rows=rows, caps=caps, prices=dict(pat=pat, native=own),
                    chess=chess.__version__, seconds=seconds))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
