"""Recount existing experiments, no engines, network, or reserved starts.

python -B research/independent/ledger.py [--replay] [--all]
--replay checks the latest 36 archives against the chess rules (python-chess).
--all prints each earlier arm too. Only the first player scores points.
"""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import sys

R = Path(__file__).resolve().parents[1]
BOOKS = {"referee/starts": R / "referee/starts.jsonl.gz",
         **{b: R / f"live/matches/{b}.jsonl.gz" for b in ("screen", "smoke")}}


def rows(path):
    with gzip.open(path, "rt") as f:
        yield from map(json.loads, f)


def elo(x):
    if 0 < x < 1:
        return 400 * math.log10(x / (1 - x))
    return math.inf if x == 1 else -math.inf


def interval(x, starts):
    mu = sum(x.values()) / len(x)
    by = defaultdict(float)
    for i, v in x.items():
        by[starts[i]["cluster"]] += v - mu
    k = len(by)
    se = math.sqrt(sum(v*v for v in by.values()) * k / (k-1)) / len(x) if k > 1 else math.nan
    return mu, mu - 1.96*se, mu + 1.96*se


def check(fen, side, game):
    import chess
    b = chess.Board(fen)
    mine = b.turn ^ side
    for t in game[2]:
        assert t[0] != "0000"
        b.push_uci(t[0])
    end = b.outcome(claim_draw=True)
    if end:
        result = 1 if end.winner is None else 2*int(end.winner == mine)
        assert [result, end.termination.name] == game[:2]
    else:
        assert game[:2] == [1, "cap"] and len(game[2]) == 400


def recount():
    books = {b: {s["id"]: s for s in rows(p)} for b, p in BOOKS.items()}
    scores, twins = {}, {}
    counts, totals = Counter(), Counter()
    for folder in ("live", "choice", "rootwise", "referee", "bigdata"):
        suffix = ".games.gz" if folder in ("live", "choice") else ".jsonl.gz"
        for p in sorted((R / folder / "matches").glob("*" + suffix)):
            data = rows(p)
            info = next(data)
            book = info.get("book", "referee/starts").removesuffix(".jsonl.gz")
            starts = books[book]
            name = p.name.removesuffix(suffix)
            latest = book == "referee/starts" and folder == "bigdata"
            pair, results = {}, Counter()
            a, b = [0]*3, [0]*3
            for s in data:
                i, games = s["id"], s["games"]
                assert i in starts and i not in pair and len(games) == 2
                pair[i] = sum(g[0] for g in games) / 4
                for c, g in enumerate(games):
                    assert g[0] in (0, 1, 2)
                    results[g[0]] += 1
                    if name in ("fam-J-frozen", "F2_FAMH_16k"):
                        twins.setdefault(name, {})[i, c] = g
                    if latest:
                        if "--replay" in sys.argv:
                            check(starts[i]["fen"], c, g)
                        for k, t in enumerate(g[2]):
                            v = a if k % 2 == c else b
                            assert t[3] <= info["cap" if v is a else "other"]
                            for j in range(3):
                                v[j] += t[j+3]
            counts[folder] += 1
            totals[folder] += len(pair)
            if book == "referee/starts":
                assert name not in scores
                scores[name] = pair
            if latest or "--all" in sys.argv or folder == "referee":
                x, lo, hi = interval(pair, starts)
                cl = len({starts[i]["cluster"] for i in pair})
                more = ""
                if latest:
                    fam = a[1] / a[0]
                    left, base = a[2] / a[0], b[2] / b[0]
                    # H36 jfam makes an additional *direct* nnue_eval_board per call.
                    raw = left + fam if name.startswith(("JFH36_", "DIAG_JFH36_")) else left
                    more = (f"  fam {fam:.4f} miss {left:.4f}/{base:.4f} "
                            f"reduction {100*(1-left/base):5.1f}% incl.parent {100*(1-raw/base):5.1f}%")
                print(f"{name:32s} {info.get('cap', '-'):>6} {len(pair):3d}/{cl:3d} "
                      f"{results[2]:3d} {results[1]:3d} {results[0]:3d}  "
                      f"{elo(x):6.1f} [{elo(lo):6.1f},{elo(hi):6.1f}]{more}")
    print("archives and pairs (reused starts):", dict(counts), dict(totals))
    with gzip.open(R / "rootwise/matches/corrhist-98304-0.json.gz", "rt") as f:
        extra = json.load(f)["rows"]
    corr = {i: (w + b)/2 for i, w, b in extra}
    print("separate rootwise correction archive:", len(corr), "pairs, Elo",
          *(round(elo(p), 1) for p in interval(corr, books["screen"])))
    x, y = twins.values()
    assert x.keys() == y.keys()
    print("FAMH vs full SEE:", len(x), "games;",
          sum([t[0] for t in x[i][2]] == [t[0] for t in y[i][2]] for i in x), "same moves;",
          sum(x[i][0] == y[i][0] for i in x), "same result")
    for file in ("audit/matches", "audit/corr_matches", "envelope/matches"):
        lines = (R / (file + ".jsonl")).read_text().splitlines()
        for s in map(json.loads, lines):
            w, d, l = s["wdl"]
            z = (w + d/2)/(w+d+l)
            assert w+d+l == 2*s["pairs"] and abs(z-s["score"]) < .0001
            if abs(elo(z)-s["elo"]) > .1:
                print("check Elo:", s["tag"], elo(z), s["elo"])
        print(file, len(lines), "aggregate WDL records")
    return books["referee/starts"], scores


def contrasts(starts, scores):
    print("Common-start contrasts, percentage points with cluster 95% intervals")

    def compare(label, *names):
        groups = [scores[n] for n in names]
        keys = set.intersection(*(set(g) for g in groups))
        x = {i: sum(g[i]*s for g, s in zip(groups, (1, -1, -1, 1))) for i in keys}
        a, b, c = interval(x, starts)
        print(f"{label:41s} {len(x):3d}  {100*a:+6.2f} [{100*b:+6.2f}, {100*c:+6.2f}]")

    for arm in ("ram", "ram-real"):
        a, b = scores[arm], scores[arm + "-b"]
        assert not a.keys() & b.keys()
        print(arm, "pooled Elo", *(round(elo(t), 1) for t in interval(a | b, starts)))
    compare("FAMH - full SEE", "F2_FAMH_16k", "fam-J-frozen")
    compare("FAMH - no SEE", "F2_FAMH_16k", "F2_NOSEE_16k")
    compare("H base - F7, T3 depth 1+", "DIAG_JF_T3_H36_D1_16k", "JF_T3_F7_D1_16k")
    compare("H base - F7, T3 depth 2+", "DIAG_JF_T3_H36_D2_16k", "JF_T3_F7_D2_16k")
    compare("H base - F7, no T3", "DIAG_JFF7_H36_D1_16k", "JF_K16_F7_D1_16k")
    compare("J10 equal 65k - equal 16k", "F2_J10_SP_65k", "F2_J10_SP_16k")
    compare("J10 equal 65k - 48960", "F2_J10_SP_65k", "F2_J10_SP_PR68k_65k")
    # Delta method for the difference of two logits on the same openings.
    a, b = scores["F2_J10_SP_65k"], scores["F2_J10_SP_PR68k_65k"]
    assert a.keys() == b.keys()
    f, g = sum(a.values())/len(a), sum(b.values())/len(b)
    diff = elo(f)-elo(g)
    slope = {i: (diff + (400/math.log(10))*((a[i]-f)/(f*(1-f))-(b[i]-g)/(g*(1-g))))
             / math.log2(65536/48960) for i in a}
    print("J10 local Elo per doubling", *(round(t, 1) for t in interval(slope, starts)))
    compare("J10 plus RAM - J10, 16k", "F2_J10_SP_RC_16k", "F2_J10_SP_16k")
    compare("J10 x RAM interaction, H-H fixed 50%", "F2_J10_SP_RC_16k", "F2_J10_SP_16k", "ram16", "draw")
    compare("J1+T3 32 - 16", "F2_J1H36_T3_32_16_16k", "F2_J1H36_T3_16_8_16k")
    compare("Judge - parent, 65k", "fam-65", "fam-own-65")
    compare("stack - RAM, 65k", "stack", "ram")
    compare("RAM+S - RAM, both 59584", "ram-real-b", "ram-price-b")
    compare("RAM - H, both 59584", "ram-price-b", "slow-b")
    d2 = "JFH36_D2_RCS_PR68k_65k"
    compare("D2+RC+S - D2, different caps", d2, "JFH36_D2_PR68k_65k")
    compare("D2+RC+S - RC+S, different caps", d2, "ram-real")
    compare("D2+RC+S - D1+RC+S, different caps", d2, "JFH36_D1_RCS_PR68k_65k")
    compare("glob - bucket D1, 16k", "DIAG_JFH36_GLOB_16k", "DIAG_JFH36_D1_16k")
    compare("glob - bucket D1, 51008", "JFH36_GLOB_D1_PR68k_65k", "JFH36_D1_PR68k_65k")
    compare("glob - bucket, change across budgets", "DIAG_JFH36_GLOB_16k", "DIAG_JFH36_D1_16k",
            "JFH36_GLOB_D1_PR68k_65k", "JFH36_D1_PR68k_65k")


if __name__ == "__main__":
    starts, scores = recount()
    scores["draw"] = dict.fromkeys(starts, .5)
    contrasts(starts, scores)
