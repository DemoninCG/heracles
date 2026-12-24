"""P1: freeze both matchings before exposing either to the timing suites."""
import gzip
import itertools
from pathlib import Path
import subprocess as sp
import tempfile
import warnings

import chess
import networkx as nx
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from layout import ARMS, DATA, HERE, LAB, OUT, PINS, control, digest, load, materialize, reference
from disks import PANEL, bench, hash_rows
from player import save
from wide import guarded, lab

D31 = LAB/"discovery/pilot/lanes"
PROBE = LAB/"trials/probe.c"
LANES = LAB/"discovery/lanes.h"
TICK = 123728


def freeze(path, obj):
    if path.exists():
        assert load(path) == obj, path
    else:
        save(path, obj)


def keys(lines):
    for line in lines:
        if line.startswith("+"):
            board.push_uci(line[1:])
            continue
        if not line.startswith("?"):
            board = chess.Board(line.lstrip("!"))
        if not line.startswith("!"):
            yield tuple(board.fen().split()[:4])


def design():
    path = D31/"design.json"
    assert digest(path) == "c2b5cf4b92a3d47817963dfc7cdc2c18ba2b2ae6f0ba7a7c33f06624424c2ced"
    d = load(path)
    lines = d["lines"]
    assert lines.count("?") == 128 and lines.count("? 10240 0") == 64 and d["nodes"] == 65536
    roots = set(keys(lines))
    assert len(roots) == 192
    for _, _, check, _ in bench.guest.check.suites():
        assert roots.isdisjoint(keys(check))
    assert digest(lab.BOOK) == load(HERE.parents[1]/"w2/evidence/panels.json")["book"]
    assert roots.isdisjoint(keys(lab.book(33000, 34200)))
    return d["nodes"], lines


def observe(root, width, flags):
    """D31 bitsets; count the actual 2:84 zero-low read even for negative high."""
    assert digest(LANES) == "d2d9499f32f54f70c5699497db10fda60694d69aaf6726cd9de5d7597d3d2de5"
    assert digest(PROBE) == "ee3c3a97ddce77c27d6b76e6f0d605ef7b34cd0535f4a2004ab0f51a16aa6e3a"
    lane = LANES.read_text().replace("48", str(width)).replace("k < 24", f"k < {width//2}")
    lane = lane.replace("lo > 0 || (!lo && high)", "lo >= 0")
    code = PROBE.read_text().replace('#include "traffic.h"', lane)
    code = code.replace("traffic_report();", "finish_lanes();")
    code = code.replace("move_to_str(res.best_move, move);", "observe_report(); move_to_str(res.best_move, move);")
    exe = root/"observer"
    sp.run(["gcc", "-std=c99", "-O3", "-mpopcnt", "-DTRAFFIC_AUDIT", "-DRELEASE_PROBE", *flags,
            "-I", root/"heracles/engine", "-x", "c", "-", "-o", exe], input=code.encode(), check=True)
    return exe


def histogram(exe, width, n, lines, expected):
    run = sp.run([exe, str(n)], input=("\n".join(lines)+"\n").encode(), capture_output=True, check=True)
    rows = run.stdout.decode().splitlines()
    assert hash_rows(rows) == expected
    data = np.frombuffer(run.stderr, dtype="<u4")
    counts = data[:len(rows)*7].reshape(-1, 7).astype(np.int64)
    assert (counts[:, :4].sum(1) == counts[:, 6]*width).all()
    raw = data[counts.size:]
    hist = raw.reshape(width, width, 4, 4).astype(np.int64)
    i, j = np.triu_indices(width, 1)
    assert not hist[j, i].any()
    hist[j, i] = hist[i, j].transpose(0, 2, 1)
    scalar = counts.sum(0)
    assert (hist.sum((2, 3)) == 2*scalar[6]).all()
    assert np.array_equal(hist, hist.transpose(1, 0, 3, 2))
    marginal = hist[:, 0].sum(2)
    assert (hist.sum(3) == marginal[:, None, :]).all()
    diag = hist[np.arange(width), np.arange(width)]
    assert (diag == marginal[:, :, None]*np.eye(4, dtype=int)).all()
    audit = np.zeros(6, dtype=np.int64)
    for (lo, hi), count in np.ndenumerate(hist[::2, 1::2].trace(axis1=0, axis2=1)):
        upper = hi >= 2 or (hi == 1 and lo >= 1)
        audit[2*upper+(lo >= 1)] += count
        audit[4] += count*((lo == 1)+(hi == 1 and upper))
        audit[5] += count*((lo == 3)+(hi == 3))
    assert np.array_equal(audit, scalar[:6])
    info = dict(searches=len(rows), nodes=sum(int(x.split()[-1]) for x in rows), trace=expected,
                inputs=hash_rows(lines), evaluations=int(scalar[6]), scalar=audit.tolist())
    return hist, raw, info


def match(costs):
    """Integer blossom, with one lower-order bit per undirected edge for ties."""
    width = len(costs)
    edges = list(itertools.combinations(range(width), 2))
    weight = [int(min(costs[i, j], costs[j, i])) for i, j in edges]
    graph = nx.Graph()
    for k, (i, j) in enumerate(edges):
        graph.add_edge(i, j, weight=(weight[k] << len(edges)) - (1 << (len(edges)-1-k)))
    chosen = sorted(tuple(sorted(p)) for p in nx.min_weight_matching(graph))
    assert sorted(itertools.chain(*chosen)) == list(range(width))
    # Independent optimization of the unperturbed objective, one edge per lane.
    incidence = np.zeros((width, len(edges)), dtype=np.int8)
    for k, (i, j) in enumerate(edges):
        incidence[[i, j], k] = 1
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Unrecognized options detected.*threads")
        sol = milp(weight, integrality=1, bounds=Bounds(0, 1), constraints=LinearConstraint(incidence, 1, 1),
                   options=dict(threads=1, mip_rel_gap=0.0))
    assert sol.success and sol.mip_gap == 0 and (incidence[:, sol.x > .5].sum(1) == 1).all()
    assert sum(min(costs[i, j], costs[j, i]) for i, j in chosen) == round(sol.fun)
    return chosen


def plans(hist, prices):
    width = len(hist)
    costs = hist.reshape(width, width, 16) @ prices
    original = [(i, i+1) for i in range(0, width, 2)]
    result = {}
    for arm, pairs in zip(ARMS, (original, original, match(costs)), strict=True):
        order = []
        for i, j in pairs:
            if arm != "identity" and costs[j, i] < costs[i, j]:
                i, j = j, i
            order.extend([i, j])
        result[arm] = dict(order=order, inverse=np.argsort(order).tolist(), **price(hist, order, prices))
    return result


def price(hist, order, prices):
    bins = hist[order[::2], order[1::2]].sum(0).ravel()
    return dict(bins=bins.tolist(), clocks=int(bins @ prices))


def run(name, fitting):
    ref = reference(name)
    width = control(name)["net"]["H"]
    assert digest(D31/"nomination.json") == "5447b56dd14fa72debe459b699e7eef482eafae96c4089b0f1994ecfcf2e7969"
    prices = load(D31/"nomination.json")["book"]["2:84"]["cost"]
    path = DATA/(name+"-fit.json")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        _, flags = materialize(name, "identity", root)
        exe = observe(root, width, flags)
        if fitting:
            clean = bench.probe(root, flags)
            assert digest(clean) == ref["jit"]["host"]
            n, lines = design()
            hist, raw, info = histogram(exe, width, n, lines, hash_rows(bench.trace(clean, n, lines)))
            counts = DATA/(name+"-counts.gz")
            if not counts.exists():
                counts.write_bytes(gzip.compress(raw.tobytes(), mtime=0))
            assert gzip.decompress(counts.read_bytes()) == raw.tobytes()
            arms = plans(hist, prices)
            freeze(path, dict(plan=digest(HERE/"plan.md"), disk=PINS[name], host=digest(clean), observer=digest(exe),
                              counts=digest(counts), design=info, body="2:84", prices=prices, arms=arms))
            print(name, info["evaluations"], "fit evaluations", {a: r["clocks"] for a, r in arms.items()}, flush=True)
            return
        fit = load(path)
        assert fit["observer"] == digest(exe) and fit["prices"] == prices and fit["plan"] == digest(HERE/"plan.md")
        suites = {}
        for key, n, lines, _ in bench.guest.check.suites():
            if key not in PANEL:
                continue
            base = ref["jit"]["suites"][key]
            hist, _, info = histogram(exe, width, n, lines, base["trace"])
            assert info["nodes"] == base["nodes"] and info["searches"] == base["searches"]
            arms = {a: price(hist, r["order"], prices) for a, r in fit["arms"].items()}
            suites[key] = dict(**info, arms=arms, ticks=base["ticks"])
        ticks = sum(s["ticks"] for s in suites.values())
        assert ticks == ref["total"]["ticks"]
        estimates = {}
        for arm in ARMS:
            saved = sum(s["arms"]["identity"]["clocks"]-s["arms"][arm]["clocks"] for s in suites.values())
            estimates[arm] = dict(clocks=saved, pct=round(100*saved/(ticks*TICK), 6),
                                  build=arm == "identity" or 500*saved >= ticks*TICK)
        freeze(DATA/(name+"-predict.json"), dict(fit=digest(path), suites=suites, tick=TICK, estimates=estimates))
        print(name, estimates, flush=True)


if __name__ == "__main__":
    guarded()
    OUT.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(exist_ok=True)
    for fitting in (True, False):
        for name in PINS:
            run(name, fitting)
