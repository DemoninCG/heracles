"""Recompute paired results from the small evidence files without local engines.

Run with Python 3 and NumPy. Each score in a fixed match is for the named
challenger, including the second (Black) leg. F3 has one record per game
and stores scores in the positive design row's perspective instead.
"""
from collections import Counter
import gzip
import hashlib
from itertools import accumulate
import json
import math
from pathlib import Path
import statistics
import sys

DIR = Path(__file__).resolve().parent/"evidence"


def load(tag):
    return json.loads((DIR/(tag+".json")).read_text())


def ledger(tag, sha):
    raw = gzip.decompress((DIR/(tag+".jsonl.gz")).read_bytes())
    assert hashlib.sha256(raw).hexdigest() == sha, tag
    return [json.loads(s) for s in raw.splitlines()]


def elo(p):
    p = max(1e-6, min(p, 1-1e-6))
    return 400*math.log10(p/(1-p))


def sign_flip(penta):
    """Two-sided sensitivity check assuming exchangeable labels within each pair."""
    a, b, _, d, e = penta
    gap = abs(2*(e-a)+d-b)
    if not gap:
        return 1.
    # In half-points, n pairs contribute ±2 and m pairs contribute ±1.
    # Count the signs giving 4*i + 2*j - 2*n - m <= -gap, then reflect.
    n, m = a+e, b+d
    cdf = list(accumulate(math.comb(m, j) for j in range(m+1)))
    tail = 0
    for i in range(n+1):
        j = (2*n+m-gap-4*i)//2
        if j < 0:
            break
        tail += math.comb(n, i)*cdf[min(j, m)]
    return 2*tail/(1 << (n+m))


def match(tag, result):
    rows = ledger(tag, result["ledger"])
    clock = tag in ("R2", "R3")
    if "design" in result:
        test, base = result["test"], result["base"]
        assert result["design"] == [test, base, result["nodes"], *result["lines"]]
        assert result["book"] == load("gate")["book"] and result["match"] == load("C1")["match"]
        assert set(result["engines"]) == {test, base}
        if tag.startswith("D-"):
            assert result["nodes"] == 98304 and base == "base" and tag == "D-"+test
            if test == "tuned":
                tune, check = load("T1"), result["gate"]
                assert tune["eligible"] and check["settings"] == tune["frozen"][tune["choice"]]
                assert check["runtime"] == tune["plan"]["engine"] and check["fixed"] == result["engines"][test]
                assert check["identical"] and check["searches"] == 199 and result["lines"] == [10100, 10612]
            else:
                assert result["lines"] == [11000, 11512]
    if clock:
        cfg = rows.pop(0)
        assert cfg["name"] == tag and cfg["sha256"] == result["disks"] and cfg["period"] == 432000
        assert cfg["sprt"] is None and cfg["lines"] == result["lines"]
        if tag == "R3":
            deck = load("openings")
            fens = "\n".join(r["fen"] for r in sorted(rows, key=lambda r: r["line"]))
            assert deck["book"] == result["book"] and cfg["lines"] == deck[tag]["lines"]
            assert hashlib.sha256(fens.encode()).hexdigest() == deck[tag]["sha256"]
        assert all([g["a_white"] for g in r["games"]] == [True, False] for r in rows)
        assert all(sum(g["a_score"] for g in r["games"]) == 2*r["y"] for r in rows)
        a, b = [sum(g[k] for r in rows for g in r["games"]) for k in ("a_nodes", "b_nodes")]
        assert [a, b] == [d["nodes"] for d in result["audit"]]
        assert result["node_ratio_a_over_b"] == round(a/b, 3)
        assert result["passed"] == (result["ci95"][0] > 0 and not result["ends"].get("ILLEGAL"))
        if "--moves" in sys.argv:
            from clock_audit import review
            assert review(rows) == result["audit"]
        rows = [[r["line"], *[[g["a_score"], g["plies"], g["end"]] for g in r["games"]]]
                for r in rows]
    lo, hi = result["lines"]
    assert len(rows) == result["pairs"] == hi-lo
    assert sorted(r[0] for r in rows) == list(range(lo, hi))
    scores = [(a[0]+b[0])/2 for _, a, b in rows]
    games = [leg for _, *legs in rows for leg in legs]
    counts = Counter(g[0] for g in games)
    reasons = Counter(g[2] for g in games)
    assert all(g[0] in (0, .5, 1) and 0 <= g[1] <= 400 for g in games)
    assert result["wdl"] == [counts[k] for k in (1, .5, 0)]
    assert result["penta"] == [scores.count(i/4) for i in range(5)]
    assert result["ends" if clock else "reasons"] == reasons
    plies = sum(g[1] for g in games)
    if clock:
        assert result["mean_plies"] == round(plies/len(games), 1)
    else:
        assert result["plies"] == plies
    mean = statistics.mean(scores)
    deviation = statistics.stdev if clock else statistics.pstdev
    width = 1.96*deviation(scores)/math.sqrt(len(scores))
    places = 1 if clock else 2
    assert result["score"] == round(mean, 4 if clock else 5)
    assert result["elo"] == round(elo(mean), places)
    assert result["ci95"] == [round(elo(p), places) for p in (mean-width, mean+width)]
    caps = [g for g in games if g[2].lower() == "cap"]
    assert all(g[0] == .5 for g in caps)
    shift = len(caps)/2/len(games)
    print(f'{tag:12} {len(games):5d} games   {elo(mean):+6.1f} {str(result["ci95"]):>18}'
          f'   {len(caps):3d} caps → [{elo(mean-shift):+.1f}, {elo(mean+shift):+.1f}]'
          f'   sign-flip p={sign_flip(result["penta"]):.4g}')
    if clock or tag == "I1":
        for i, color in enumerate(("White", "Black"), 1):
            legs = Counter(r[i][0] for r in rows)
            print(f'  as {color}: {legs[1]}/{legs[.5]}/{legs[0]}')
    if clock:
        if caps:
            # Re-pair before estimating uncertainty; a cap can change the
            # within-opening points total in either direction.
            for value, label in ((0, "losses"), (1, "wins")):
                alt = [sum(value if g[2] == "CAP" else g[0] for g in legs)/2 for _, *legs in rows]
                m = statistics.mean(alt)
                bound = 1.96*statistics.stdev(alt)/math.sqrt(len(alt))
                print(f'  caps as {label}: {elo(m):+.1f} [{elo(m-bound):+.1f}, {elo(m+bound):+.1f}]')
        for name, d in zip((result["test"], "base"), result["audit"], strict=True):
            print(f'  {name}: {d["turns"]:,} searches, {d["hard"]:,} interrupted, '
                  f'{d["nodes"]/d["turns"]:,.0f} counts/turn, {60*d["nodes"]/d["debit"]:.1f} counts/s charged, '
                  f'mean depth {d["depth"]/d["turns"]:.2f}')
    return len(games)


def signs(seed, first, n):
    import numpy as np
    rng = np.random.default_rng([seed, first])
    cols = rng.choice(np.arange(1, 16), size=n, replace=False)
    direction = rng.choice([-1, 1], size=n)
    rows = rng.permutation(16)
    return np.array([[(-1)**int(i & j).bit_count() for j in cols] for i in rows])*direction


def mirror(result):
    import numpy as np
    rows = sorted(ledger("F3", result["ledger"]))
    plan = result["plan"]
    assert plan["book"] == load("gate")["book"] and plan["parent"] == 4
    assert plan["engine_sha256"] == result["gate"]["uci"]
    assert plan["head_checksums"] == result["gate"]["sums"]
    a, b = rows[::2], rows[1::2]
    assert len(a) == len(b) == result["pairs"]
    assert [r[0] for r in a] == list(range(*plan["lines"]))
    assert all(w[:2] == z[:2] and [w[2], z[2]] == [0, 1] for w, z in zip(a, b))
    assert all(r[6:8] == [98304, 98304] and r[3] in (0, .5, 1) for r in rows)
    x = np.array([r[1] for r in a])
    y = np.array([(w[3]+z[3])/2 for w, z in zip(a, b)])
    for i in range(0, len(a), 16):
        np.testing.assert_array_equal(x[i:i+16], signs(plan["seed"], a[i][0], len(plan["factors"])))
    assert Counter(r[5] for r in rows) == result["reasons"]
    assert np.all(abs(x) == 1) and np.all(x.sum(0) == 0)
    np.testing.assert_array_equal(x.T @ x, len(x)*np.eye(x.shape[1]))
    assert result["penta"] == [int(sum(y == i/4)) for i in range(5)]
    # Iteratively fit the mean, then propagate each complete pair's
    # residual through the inverse information matrix.
    beta = np.zeros(x.shape[1])
    for _ in range(20):
        p = 1/(1+np.exp(-(x @ beta)))
        info = (x.T*(p*(1-p))) @ x
        residual = x.T*(y-p)
        step = np.linalg.solve(info, residual.sum(1))
        if abs(step).max() < 1e-12:
            break
        beta += step
    assert abs(step).max() < 1e-12
    sd = np.linalg.norm(np.linalg.solve(info, residual), axis=1)
    for factor, e, se in zip(plan["factors"], beta, sd):
        effect = result["effects"][factor]
        scale = 400/math.log(10)
        assert round(float(e*scale), 2) == effect["elo"]
        assert round(float(se*scale), 2) == effect["se"]
        assert [round(float((e+d*se)*scale), 2) for d in (-1.96, 1.96)] == effect["ci95"]
        print(f'F3 {factor:9} {effect["elo"]:+6.1f} {effect["ci95"]}')
    return len(rows)


def tune(r):
    """Recover every perturbed pair and all three frozen settings from game results."""
    import numpy as np
    batches = ledger("T1-training", r["training"])
    plan = r["plan"]
    assert plan["engine"] == load("F3")["plan"]["engine_sha256"]
    assert plan["book"] == load("gate")["book"] and plan["nodes"] == 98304
    assert len(batches) == plan["batches"] == 24
    keys = list(plan["space"])
    default, unit, low, high = np.array(list(plan["space"].values()), float).T

    def encode(v):
        return dict(zip(keys, np.rint(np.clip(v, low, high)).astype(int).tolist()))

    assert encode(default) == r["frozen"]["U"]
    for i, arm in enumerate(("A", "B", "J")):
        keep = np.array([arm == "J" or (k in ("gain", "tempo")) == (arm == "A") for k in keys])
        v, tail = default.copy(), []
        for t, batch in enumerate(batches):
            assert batch["k"] == t and len(batch["settings"]) == len(batch["games"]) == 48
            start = 9000+16*t
            block = signs(plan["seed"], start, len(keys))
            c = (1+t/4)**-.101
            grad = np.zeros_like(v)
            for j, direction in enumerate(block):
                p = 16*i+j
                line, a, b = batch["games"][p]
                assert line == start+j and all(leg[0] in (0, .5, 1) for leg in (a, b))
                delta = c*unit*direction*keep
                assert [encode(v+delta), encode(v-delta)] == batch["settings"][p]
                grad += 2*(a[0]+b[0]-1)*direction
            v = np.clip(v + .075*(1+t/4)**-.602/c*grad*unit*keep, low, high)
            np.testing.assert_allclose(v, batch["theta"][arm], rtol=0, atol=1e-10)
            if t >= 12:
                tail.append(v)
        assert encode(np.mean(tail, axis=0)) == r["frozen"][arm]
    results = r["results"]
    assert set(results) == {"A", "B", "J", "direct"}
    for tag, test in results.items():
        if tag != "direct":
            assert test["test"] == tag and test["base"] == "U"
        if not test.get("identical"):
            assert test["nodes"] == plan["nodes"]
            assert test["lines"] == ([9700, 10084] if tag == "direct" else [9400, 9656])
    best = max(("A", "B"), key=lambda key: results[key]["score"])
    direct = results["direct"]
    assert direct["test"] == "J" and direct["base"] == best
    assert r["choice"] == ("J" if direct["ci95"][0] > 0 else best)
    assert r["eligible"] == (results[r["choice"]]["score"] > .5)
    print(f"T1: {96*len(batches):,} training games (excluded from total); settings reproduced.")


def builds():
    """Link the match ledgers to the timed applications and recompute their prices."""
    guest = load("guest")
    gate = load("gate")
    assert guest["base"]["jit"]["application"] == gate["base"]["application"] == guest["disabled"]["jit"]["application"]
    prices = {}
    for name, build in guest.items():
        jit = build["jit"]
        assert jit["tt_bytes"] == 2097152 and jit["free"] >= 0
        assert all(jit[k] == guest["base"]["jit"][k] for k in ("rom", "maxplus"))
        assert sum(s["searches"] for s in jit["suites"].values()) == 299
        if "interp" in build:
            interp = build["interp"]
            assert all(interp[k] == jit[k] for k in ("disk", "application", "maxplus", "rom", "host", "flags"))
            assert sum(s["searches"] for s in interp["suites"].values()) == 51
            for suite, s in interp["suites"].items():
                assert suite.startswith("special-") and s["trace"] == jit["suites"][suite]["trace"]
        if "stack" in build:
            mark = build["stack"]
            assert mark["disk"] == jit["disk"] and mark["remaining"].keys() == jit["suites"].keys()
            assert all(0 < n <= mark["marked"] for n in mark["remaining"].values())
        if "verify" in build:
            v = build["verify"]
            assert v["disk"] == jit["disk"] and v["tt"] == jit["tt_bytes"]
            assert v["allocations"][8:] == [3, v["free_heap"], v["max_block"]]
            assert v["accelerator_mask"] == 3 and v["free_heap"] > 120*1024
            assert [p[1:] for p in v["guest_perft"]] == [[4, 197281], [3, 97862], [3, 9467]]
        for field in ("ticks", "nodes"):
            assert build[field] == sum(v[field] for k, v in jit["suites"].items() if not k.startswith("special-"))
        ratio = (build["ticks"]*guest["base"]["nodes"])/(build["nodes"]*guest["base"]["ticks"])
        prices[name] = 141*math.log2(ratio)
        assert round(prices[name], 2) == build["cost_at_98k"]
        assert round((ratio-1)*100, 4) == build["overhead_pct"]
        if name.startswith("solo-") or name in ("disabled", "key16", "fast"):
            ref = name.replace("solo-", "f3-") if name.startswith("solo-") else "base" if name == "disabled" else "full"
            assert all(v["trace"] == guest[ref]["jit"]["suites"][k]["trace"] for k, v in jit["suites"].items())
    assert guest["base"]["uci"] == load("C1")["engines"]["base"]
    # One binary per player across the short screens, deep confirmations
    # and guest builds. A Mac-only suffix may add a disk but not change UCI.
    hosts = {}
    for path in DIR.glob("*.json"):
        result = load(path.stem)
        if "design" not in result:
            continue
        for name, pin in result["engines"].items():
            assert hosts.setdefault(name, pin) == pin, (path.stem, name)
    for name, build in guest.items():
        if name.removesuffix("-mac") in hosts:
            assert build["uci"] == hosts[name.removesuffix("-mac")], name
    for name, check in load("blends").items():
        assert check["uci"] == hosts[name] and check["n"] == 8192
    if not (DIR/"choice.json").exists():
        return
    choice = load("choice")
    # Link every positive factorial lower bound to the cheapest matching
    # implementation. Check that the nomination considered all deep players.
    f3, ports = load("F3"), load("prices")
    assert set(ports) == {k for k, v in f3["effects"].items() if v["ci95"][0] > 0}
    for factor, p in ports.items():
        for build in p["ports"]:
            assert build["identical"] and build["searches"] == 199 and build["switches"] == [factor]
            assert build["switchboard"] == f3["plan"]["engine_sha256"]
            assert build["uci"] == guest[build["gate"]]["uci"]
            assert build["price"] == round(prices[build["gate"]], 2)
        assert choice["screens"][factor]["build"] == min(p["ports"], key=lambda v: v["price"])["gate"]
    deep = {load(p.stem)["test"] for p in DIR.glob("D-*.json")}
    assert set(choice["screens"]) == deep | set(ports) | {load("Q2")["test"]}
    for key, row in choice["screens"].items():
        result = load(row["stage"])
        assert result["ledger"] == row["ledger"]
        effect = result["effects"][key] if row["stage"] == "F3" else result
        assert row["ci95"] == effect["ci95"] and row["elo"] == effect["elo"]
        if "build" in row:
            assert row["price"] == round(prices[row["build"]], 2)
            if row["stage"] != "F3":
                assert result["engines"][key] == guest[row["build"]]["uci"]
        assert row["qualified"] == (row["ci95"][0] > 0 and row["elo"] > row["price"])
    name = choice["player"]
    if not name:
        return
    assert all(choice["screens"][k]["qualified"] for k in choice["components"])
    net = {k: r["elo"]-r["price"] for k, r in choice["screens"].items() if r["qualified"]}
    tuned = net.pop("tuned", None)
    if tuned is not None and tuned > max(net.values(), default=0):
        assert choice["components"] == ["tuned"]
    elif set(net) <= {"CONTH", "SE", "main", "q32"}:
        # Mutually compatible, so every qualified feature must be present.
        assert set(choice["components"]) == set(net)
    player = load("player")
    assert hashlib.sha256((DIR/"player.patch.gz").read_bytes()).hexdigest() == player["compressed_sha256"]
    assert player["revision"] == gate["revision"] == choice["revision"]
    assert player["flags"] == guest[name]["jit"]["flags"]
    assert player["uci"] == choice["uci"] == guest[name]["uci"]
    if name == "integrated":
        check = load("integrated")
        assert check["switches"] == choice["components"] and check["uci"] == player["uci"]
        assert check["identical"] and check["searches"] == 199 and check["submissions"] == 299
        assert check["probe"] == guest[name]["jit"]["host"]
        if (DIR/"parent_audit.json").exists():
            audit = load("parent_audit")
            assert audit["probe"] == check["probe"] and audit["player"] == player["uci"]
            assert audit["warm_source"] == hashlib.sha256((DIR/"warm.json.gz").read_bytes()).hexdigest()
            for phase, n in (("cold", 128), ("warm", 640)):
                groups = audit[phase]
                for d in groups.values():
                    assert d["searches"] == n and d["visits"] >= d["below_beta"] >= d["short_by_100"] >= 0
                for key in ("raw_only", "corrected_only"):
                    c = Counter(groups[key])+Counter(groups["both"])
                    print(f'I1a {phase} {key.split("_")[0]}: {c["below_beta"]:,}/{c["visits"]:,} false highs '
                          f'({100*c["below_beta"]/c["visits"]:.4f}%), {c["short_by_100"]} by ≥100 cp.')
    for key in ("disk", "application"):
        assert player[key] == choice[key] == guest[name]["jit"][key]
    i = load("I1")
    assert i["engines"] == {name: player["uci"], "base": gate["base"]["uci"]}
    assert i["lines"] == load("openings")["I1"]["lines"] == [18500, 19268] and i["nodes"] == 98304
    assert math.isclose(i["cost"], prices[name]) and i["passed"] == (i["ci95"][0] > 0 and i["elo"] > prices[name])
    print(f'I1: {name}, {prices[name]:.2f} estimated Elo cost; passed: {i["passed"]}.')
    if (DIR/"R3.json").exists():
        r = load("R3")
        assert i["passed"] and r["lines"] == [28000, 28256] and r["host_ledger"] == i["ledger"]
        assert r["disks"] == [player["disk"], "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"]
        assert r["test"] == name and {"verify", "stack", "interp"} <= guest[name].keys()
        assert all(r[k] == guest[name]["jit"][k] for k in ("rom", "maxplus"))
        stops = load("R3-stops")
        assert stops["match"] == "R3" and stops["players"] == [name, "base"] and stops["source"] == r["ledger"]
        assert stops["games"] == 2*r["pairs"] and stops["turns"] == [d["turns"] for d in r["audit"]]
        assert stops["probes"] == [guest[k]["jit"]["host"] for k in stops["players"]]


def main():
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    total = 0
    for path in sorted(DIR.glob("*.json")):
        tag = path.stem
        r = load(tag)
        if tag == "F3":
            total += mirror(r)
        elif tag == "T1":
            tune(r)
            for test in r["results"].values():
                a, b = test["test"], test["base"]
                if test.get("identical"):
                    assert r["frozen"][a] == r["frozen"][b]
                else:
                    total += match(f"T1-{a}-{b}", test)
        elif "ledger" in r:
            total += match(tag, r)
    builds()
    print(f"{total:,} evaluation games checked. Cap ranges assign every cap a loss or a win.")


if __name__ == "__main__":
    main()
