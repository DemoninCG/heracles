"""Apply M4's fixed development panel to one new standalone trial probe."""
from pathlib import Path
import subprocess as sp
import sys
import time

import chess

from games import HERE, PROBE, digest, load, preflight, save


def board(moves):
    b = chess.Board()
    for m in moves:
        assert b.push_uci(m)
    return b


def probe(prefix, nodes, warm=False, exe=PROBE):
    """Reconstruct the prior own turns in a fresh process for each history."""
    moves = prefix.split()
    cmd = ["!"+chess.STARTING_FEN]
    for j, m in enumerate(moves):
        if warm and j >= 10 and len(moves)-j in (2, 4):
            cmd.append("?")
        cmd.append("+"+m)
    log = sp.check_output([exe, str(nodes)], input="\n".join(cmd)+"\n?\n", text=True)
    m, s, d, n = log.splitlines()[-1].split()[-4:]
    return [m, int(s), int(d), int(n)]


def native(history):
    b = board(history.split())
    done = b.outcome(claim_draw=True)
    if done:
        return [None, .5 if done.winner is None else int(done.winner != b.turn), 0, 0, "rule"]
    m, cp, depth, n = probe(history, 16384)
    assert b.parse_uci(m)
    return [cp, 1/(1+10**(cp/628)), depth, n, "logistic"]


def screen(exe, dest):
    assert not dest.exists()
    pins = preflight("M4.md")
    path = HERE/"forecasts.json.gz"
    for f in (path, Path(__file__)):
        pins[f.name] = digest(f)
    pins["candidate"] = digest(exe)
    assert pins[path.name] == "06d9a1246e3c5058864b343f252c6e7b1d7e507988c4a2a4afd8a40ac3333999"
    ref = load(path)
    assert all(pins[k] == ref["pins"][k] for k in ("M4.md", "manifest.json", "probe-X"))
    prices = ref["prices"]["native"]
    extra, turns, diff = {}, [], []

    def value(key):
        if key in prices:
            return prices[key][1]
        if key not in extra:
            extra[key] = native(key)
        return extra[key][1]

    tic = time.monotonic()
    for i, leg, h, cells in ref["roots"]:
        t = probe(h, ref["cap"], warm=True, exe=exe)
        assert board(h.split()).parse_uci(t[0]) and 0 < t[3] <= ref["cap"]
        turns.append(t)
        x = cells["X"][0]
        if t[0] != x:
            diff.append(value(h+" "+t[0])-value(h+" "+x))
    assert digest(exe) == pins["candidate"] and len(turns) == 448
    score = 100*sum(diff)/len(turns)
    matches = [k for k in ref["scores"]["native"]
               if all(t == r[-1][k] for t, r in zip(turns, ref["roots"], strict=True))]
    for k in matches:
        assert score == ref["scores"]["native"][k] and not extra
    if pins["candidate"] == pins["probe-X"]:
        assert matches == ["X"]
    print(f"{len(diff)}/448 changes, {score:+.5f} native pp/root, exact panel matches: {matches}")
    save(dest, dict(pins=pins, cap=ref["cap"], turns=turns, new_prices=extra, changes=len(diff),
                    native_pp_per_root=score, matches=matches, seconds=round(time.monotonic()-tic, 2)))


if __name__ == "__main__":
    screen(PROBE if sys.argv[1] == "X" else Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
