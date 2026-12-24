"""Reprice every D31 branch layout at each P1 reader site (both views)."""
import hashlib
import json
from pathlib import Path
import sys
from time import process_time_ns

import numpy as np

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
OUT = LAB/"build/soft/shared"
sys.path[:0] = [str(LAB/"discovery"), str(HERE.parent/"next"), str(HERE.parent/"paths")]
import lane_solve
from restore_next import PLAYER, WIDE, digest, load, rematched
from restore_paths import HASH, RECORDS
from player import guarded, save

P1 = LAB/"review/measurement/architecture/wide_pairs/evidence"


def key(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def visits(player):
    ref = rematched(player)
    path = P1/(player+"-match-visits.json")
    pred = P1/(player+"-predict.json")
    assert digest(path) == ref["visits"] and digest(pred) == ref["prediction"]
    path2 = RECORDS/(player+"-local.json")
    assert digest(RECORDS/"hashes.json") == HASH and digest(path2) == load(RECORDS/"hashes.json")[path2.name]
    p2 = load(path2)
    rows = load(path)
    assert rows["disk"] == ref["jit"]["disk"]
    prediction = load(pred)
    prices = lane_solve.load(lane_solve.DATA/"nomination.json")["book"]["2:84"]["cost"]
    bins = []
    for k in ("ordinary", "late", "second"):
        a = np.array(rows["suites"][k]["pairs"], dtype=np.int64)
        s = prediction["suites"][k]
        assert s["trace"] == p2["jit"]["suites"][k]["trace"]
        assert a.shape == (32 if player == PLAYER else 56, 16) and a.min() >= 0
        assert (a.sum(axis=1) == 2*s["evaluations"]).all()
        assert a.sum(axis=0).tolist() == s["arms"]["match"]["bins"]
        assert int(a.sum(axis=0) @ prices) == s["arms"]["match"]["clocks"]
        bins.append(a)
    return sum(bins), prices, p2["total"]["ticks"]*123728


def catalog():
    lock = load(lane_solve.DATA/"nomination.json")
    assert digest(Path(lane_solve.__file__)) == lock["solver"]
    menu = {}
    for mask in range(8):
        all_rows = list(lane_solve.variants(mask))
        assert len(all_rows) == lock["graphs"][str(mask)][0]
        for j, r in enumerate(all_rows):
            menu[f"{mask}/{j:03}"] = r
    assert len(menu) == 3348
    index = {key(x) for x in menu.values()}
    assert all(key(x) in index for k, x in lock["book"].items() if k != "Q")
    return menu


def reduce(rows):
    """Input (name, installed bytes, per-site clocks). Keep domination witnesses."""
    kept, proofs = [], {}
    for name, size, costs in sorted(rows, key=lambda r: (r[1], sum(r[2]), r[0])):
        for other, _, vector in kept:
            if all(x <= y for x, y in zip(vector, costs, strict=True)):
                proofs[name] = other
                break
        else:
            kept.append((name, size, costs))
    return kept, proofs


def nominations(rows):
    """Union all single-site frontiers, including ties."""
    out = set()
    for i in range(len(rows[0][2])):
        for name, size, v in rows:
            if not any((n < size and c[i] <= v[i]) or (n == size and c[i] < v[i])
                       for _, n, c in rows):
                out.add(name)
    return out


def problem(menu, player, extra):
    start = process_time_ns()
    hist, ref, denominator = visits(player)
    candidates = {k: r for k, r in menu.items() if extra or not r["mask"] & 1}
    # Each vector charges one MOVE and one step per visit, as does the
    # P1 template, plus the terminal return; caller-side BSR is fixed.
    rows = [(k, r["bytes"]+2, (hist @ (np.array(r["cost"])+16)).tolist()) for k, r in candidates.items()]
    kept, proofs = reduce(rows)
    book = {k: (size, c) for k, size, c in kept}
    for k, size, c in rows:
        n, v = book[proofs.get(k, k)]
        assert n <= size and all(x <= y for x, y in zip(v, c, strict=True))
    nominees = nominations(kept)
    orders = {tuple(sorted(book, key=lambda k: (book[k][1][i], k))) for i in range(len(hist))}
    fast = sum(min(col) for col in zip(*(r[2] for r in kept)))
    original = int((hist @ (np.array(ref)+16)).sum())
    one = min(sum(r[2]) for r in kept)
    assert fast <= one <= original
    return dict(player=player, extra=extra, histogram=key(hist.tolist()), catalog=key(menu),
                candidates=len(rows), checked_drops=len(proofs), proof_hash=key(proofs),
                local=sorted(nominees), orders=len(orders), menu=kept, minimum=fast,
                common=one, original=original, clocks=denominator, count=len(hist),
                ceiling_pct=round(100*(original-fast)/denominator, 6), cpu_ns=process_time_ns()-start)


def tag(player, extra):
    return player+("-long" if extra else "-base")


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    library = catalog()
    for p in (PLAYER, WIDE):
        for e in (False, True):
            r = problem(library, p, e)
            print(tag(p, e), "bodies", len(r["menu"]), "local", len(r["local"]),
                  {k: r[k] for k in ("orders", "minimum", "common", "original", "ceiling_pct", "cpu_ns")}, flush=True)
            save(OUT/(tag(p, e)+".json"), r)
