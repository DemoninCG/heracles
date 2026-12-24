"""Audit W2 game ledgers and Mac costs without any builds, trainer or match harness."""
from collections import Counter
from functools import cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

import table_audit

HERE = Path(__file__).resolve().parent
DIR = HERE/"evidence"
sys.path.insert(0, str(HERE.parent))
from v34.replay import elo, sign_flip, load as baseline


def load(name):
    return json.loads((DIR/(name+".json")).read_text())


@cache
def participants():
    original = load("models")
    records = original["players"]
    for width in (112, 128):
        if (DIR/f"models{width}.json").exists():
            batch = load(f"models{width}")
            assert all(batch[k] == original[k] for k in ("trainer", "exporter", "inputs", "data"))
            assert set(batch["players"]) == {f"W{width}_s{i}-host" for i in (1, 2)}
            records.update(batch["players"])
    return records


def disk(name):
    if name == "integrated":
        return baseline("player")["disk"]
    return load(name)["plus"]["jit"]["disk"]


def build(name):
    r = load(name)
    p, bank = r["plus"], r["bank"]
    jit, mem, stack = p["jit"], p["memory"], p["stack"]
    ref = baseline("guest")["integrated"]
    width = p["net"]["H"]
    assert jit["disk"] == mem["disk"] == stack["disk"] == bank["disk"] == p["interp"]["disk"]
    assert jit["tt_bytes"] == mem["tt"] == p["interp"]["tt_bytes"] == 2097152
    assert mem["accelerator_mask"] == (3 if width < 112 else 1)
    assert mem["free_heap"] > 120*1024 and jit["free"] >= 0 and r["resource_bytes"] == p["net"]["resource_bytes"]
    assert mem["guest_perft"] == ref["verify"]["guest_perft"]
    assert bank["direct_rows"] == 768
    assert bank["stored"] == p["net"]["bank"]["vectors"] and sum(bank["paths"].values()) == 7616
    if width >= 112:
        assert bank["paths"] == {"direct": 7616} and bank["stored"] == p["net"]["bank"]["bytes"] == 0
        assert mem["allocations"][4:6] == mem["allocations"][6:8]
        assert r["mac_flags"] == jit["flags"] + (["-Os"] if width == 128 else [])
        assert p["net"].get("shared_updates", False) == (width == 128 and p["net"]["packed_bytes"] > 75840)
        startup = load("startup")
        marks = startup["disks"][name]
        assert marks["disk"] == jit["disk"] and startup["limit"] == 2400
        assert all(0 < marks[m] <= startup["limit"] for m in ("jit", "interp"))
    else:
        assert bank["paths"]["promotion"] == 44
        assert mem["allocations"][4]-mem["allocations"][6] == p["net"]["bank"]["bytes"]+8
    assert p["guest_tables"] == p["gate"]["tables"] and p["gate"]["identical"] and p["gate"]["searches"] == 199
    model = participants()[name.split("-")[0]+("-loop" if width == 64 else "-host")]
    assert model["gate"]["uci"] == p["gate"]["uci"] and model["gate"]["tables"] == p["guest_tables"]
    assert all(model["net"][key] == p["net"][key] for key in ("model", "header", "packed_bytes"))
    assert p["screen"] == load("W64_s2-loop")["plus"]["screen"]
    assert jit["flags"] == baseline("player")["flags"] and p["gate"]["bytes"] == 5634*p["net"]["H"]+16
    assert all(jit[k] == ref["jit"][k] for k in ("maxplus", "rom"))
    raw = (DIR/(name+".headers.gz")).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == r["headers"]
    headers = json.loads(gzip.decompress(raw))
    table_audit.verify(headers["nnue_data_v33.h"], model["net"], p["gate"])
    assert sum(v["searches"] for v in jit["suites"].values()) == 299
    assert sum(v["searches"] for v in p["interp"]["suites"].values()) == 51
    assert all(jit["suites"][k]["trace"] == v["trace"] for k, v in p["interp"]["suites"].items())
    assert min(stack["remaining"].values()) > 0
    mark = r["boot"]
    assert mark["disk"] == jit["disk"]
    if mark["idle"]:
        assert mark["remaining"].keys() == jit["suites"].keys() and min(mark["remaining"].values()) > 0
    for key in ("ticks", "nodes"):
        assert p["total"][key] == sum(jit["suites"][s][key] for s in ("ordinary", "late", "second"))
        assert p["i1"][key] == ref[key]
    ratio = p["total"]["ticks"]*ref["nodes"]/(p["total"]["nodes"]*ref["ticks"])
    assert round(100*(ratio-1), 4) == p["overhead_pct"] and round(141*math.log2(ratio), 2) == p["cost"]
    print(f'{name}: {jit["free"]} free on disk, {mem["free_heap"]} heap, {p["overhead_pct"]:+.4f}% time/count')
    return ratio


def summary(scores, timed):
    # Referees differ by the finite-sample correction and output precision.
    mean = statistics.mean(scores)
    sd = statistics.stdev if timed else statistics.pstdev
    radius = 1.96*sd(scores)/math.sqrt(len(scores))
    places = 1 if timed else 2
    return dict(penta=[scores.count(i/4) for i in range(5)], elo=round(elo(mean), places),
                ci95=[round(elo(p), places) for p in (mean-radius, mean+radius)])


def clock(tag, r, rows, best):
    cfg = rows.pop(0)
    assert cfg["sha256"] == r["disks"] == [disk(r["test"]), disk(r["base"])]
    assert cfg["period"] == 432000 and cfg["sprt"] is None and cfg["lines"] == r["lines"]
    if tag == "extension-clock":
        last = 128 if (DIR/"decision128.json").exists() else 112
        assert (r["test"], r["base"]) == (load(f"decision{last}")["selected"], best)
        assert cfg["name"] == "W3-"+r["test"] and r["lines"] == [33000, 34200]
        width = load(r["test"])["plus"]["net"]["H"]
        host, deck = f"w{width}-H{width}-H64", "extension"
    else:
        assert cfg["name"] == "W2-"+r["test"]
        assert (r["test"], r["base"]) == ((best, "integrated") if tag == "clock" else (load("selection")["selected"], best))
        host = "transfer-H64-I1" if tag == "clock" else f'confirm-H{load(r["test"])["plus"]["net"]["H"]}-H64'
        deck = "clock" if tag == "clock" else "wider"
    assert r["host_ledger"] == load(host)["ledger"]
    assert all(r[k] == baseline("R3")[k] for k in ("rom", "maxplus", "driver", "harness", "clock", "period_rules"))
    rows.sort(key=lambda row: row["line"])
    starts = "\n".join(row["fen"] for row in rows)
    panel = load("panels")["decks"][deck]
    assert hashlib.sha256(starts.encode()).hexdigest() == panel["sha256"] and panel["lines"] == r["lines"]
    assert all([g["a_white"] for g in row["games"]] == [True, False] for row in rows)
    assert all(sum(g["a_score"] for g in row["games"]) == 2*row["y"] for row in rows)
    a, b = [sum(g[k] for row in rows for g in row["games"]) for k in ("a_nodes", "b_nodes")]
    assert [a, b] == [v["nodes"] for v in r["audit"]] and r["node_ratio_a_over_b"] == round(a/b, 3)
    stops = load(tag+"-stops")
    assert stops["ledger"] == r["ledger"] and stops["disks"] == r["disks"]
    assert stops["turns"] == [a["turns"] for a in r["audit"]]
    assert stops["probes"] == [load(k)["plus"]["jit"]["host"] if k != "integrated"
                              else baseline("guest")[k]["jit"]["host"] for k in (r["test"], r["base"])]
    if "--moves" in sys.argv:
        from v34.clock_audit import review
        assert review(rows) == r["audit"]
    assert r["passed"] == (r["ci95"][0] > 0 and not ({"ILLEGAL", "FLAG"} & r["ends"].keys()))
    return [[row["line"], *[[g["a_score"], g["plies"], g["end"]] for g in row["games"]]] for row in rows]


def match(tag, best):
    r = load(tag)
    raw = gzip.decompress((DIR/(tag+".jsonl.gz")).read_bytes())
    assert hashlib.sha256(raw).hexdigest() == r["ledger"] and r["book"] == load("panels")["book"]
    rows = [json.loads(s) for s in raw.splitlines()]
    timed = tag in ("clock", "wide-clock", "extension-clock")
    if timed:
        rows = clock(tag, r, rows, best)
    else:
        stage, a, b = tag.split("-")
        assert [r["test"], r["base"]] == [a, b] and r["design"] == [a, b, r["nodes"], *r["lines"]]
        assert r["match"] == baseline("I1")["match"]
        assert r["nodes"] == (16384 if stage == "screen" else 98304)
        assert r["lines"] == load("panels")["decks"][stage]["lines"]
        if stage == "transfer":
            assert r["engines"] == {"W64_s2-loop": load(best)["plus"]["gate"]["uci"],
                                    "integrated": baseline("player")["uci"]}
        else:
            models = participants()
            if stage in ("w112", "w128"):
                assert r["pair"] == load("confirm-H96-H64")["pair"]
                assert a == "H"+stage[1:] and int(b[1:]) in (64, int(a[1:])-16)
                assert r["lines"] == ([29600, 30624] if stage == "w112" else [31000, 32024])
            for side, width in zip(r["seats"], (a, b), strict=True):
                assert [s.split("-")[0] for s in side] == [f"W{width[1:]}_s{i}" for i in (1, 2)]
                assert all(r["engines"][s] == models[s]["gate"]["uci"] for s in side)
            for i in range(4):
                part = [(u[0]+v[0])/2 for line, u, v in rows if line % 4 == i]
                assert len(part)*4 == len(rows)
                assert r["seeds"][f"{1+i%2}:{1+i//2}"] == summary(part, False)
    assert len(rows) == r["pairs"] and [v[0] for v in rows] == list(range(*r["lines"]))
    scores = [(u[0]+v[0])/2 for _, u, v in rows]
    games = [g for _, u, v in rows for g in (u, v)]
    assert all(s in (0, .5, 1) and 0 <= n <= 400 for s, n, _ in games)
    assert all(r[key] == v for key, v in summary(scores, timed).items())
    assert r["score"] == round(statistics.mean(scores), 4 if timed else 5)
    assert r["wdl"] == [sum(g[0] == v for g in games) for v in (1, .5, 0)]
    assert r["ends" if timed else "reasons"] == Counter(g[2] for g in games)
    plies = sum(g[1] for g in games)
    if timed:
        assert r["mean_plies"] == round(plies/len(games), 1)
    else:
        assert r["plies"] == plies and not ({"flag", "illegal"} & r["reasons"].keys())
    print(f'{tag}: {r["wdl"]} {r["elo"]:+} {r["ci95"]}, sign-flip p={sign_flip(r["penta"]):.4g}')
    cap = "CAP" if timed else "cap"
    if any(g[2] == cap for g in games):
        assert all(g[0] == .5 for g in games if g[2] == cap)
        for v, outcome in ((0, "losses"), (1, "wins")):
            alt = [sum(v if g[2] == cap else g[0] for g in legs)/2 for _, *legs in rows]
            s = summary(alt, timed)
            print(f'  caps as {outcome}: {s["elo"]:+} {s["ci95"]}')
    return len(games)


def decisions(costs, best, ledgers):
    """Check advancement from the archived results and raw guest time ratios."""
    if "clock" in ledgers:
        r = load("transfer-H64-I1")
        assert costs[best] <= 1.19 and r["ci95"][0] > 0 and r["elo"] > 141*math.log2(costs[best])
    if not (DIR/"selection.json").exists():
        return
    # An unplayed confirmation is valid only after a screen or adjacent step stopped widening.
    active = True
    for w, b in ((80, 64), (96, 80), (96, 64)):
        key = f"H{w}-H{b}"
        price = 12*(w-b)//16
        active &= load("screen-"+key)["ci95"][1] > price
        assert ("confirm-"+key in ledgers) == active
        if active and w-b == 16:
            active = load("confirm-"+key)["elo"] >= price

    selection = load("selection")
    previous, eligible = best, {}
    for w in (80, 96):
        name = f"W{w}_s2-loop"
        price = 141*math.log2(costs[name]/costs[best])
        step = 141*math.log2(costs[name]/costs[previous])
        row = selection["estimates"][str(w)]
        assert (row["price"], row["step_price"]) == (round(price, 2), round(step, 2))
        adjacent = f"confirm-H{w}-H{w-16}"
        if adjacent not in ledgers:
            break
        gain = load(adjacent)["elo"]
        assert row["step_gain"] == gain
        if gain < 12 or gain <= step or f"confirm-H{w}-H64" not in ledgers:
            break
        direct = load(f"confirm-H{w}-H64")
        net = direct["elo"]-price
        assert (row["direct"], row["ci95"], row["net"]) == (direct["elo"], direct["ci95"], round(net, 2))
        if direct["ci95"][0] > 0 and net > 0:
            eligible[name] = net
        previous = name
    winner = max(eligible, key=eligible.get, default=None)
    assert selection["selected"] == winner
    print("Wider clock choice:", winner)


def extension(costs, best, ledgers):
    """Recompute W3 qualification and selection independently of the driver."""
    if (DIR/"holdout.json").exists():
        validation = load("holdout")
        assert validation["evaluator"] == hashlib.sha256((HERE/"holdout.c").read_bytes()).hexdigest()
        assert validation["positions"] == 1036576
        assert validation["control"] == participants()["W96_s2-host"]["validation"]
        if (DIR/"decision128.json").exists():
            assert validation["players"].keys() == participants().keys()
        for name, row in validation["players"].items():
            assert row["header"] == participants()[name]["net"]["header"] and 0 < row["mse"] < 1
    eligible, rows = {}, {}
    for h in (112, 128):
        if h == 128 and (DIR/"models128.json").exists():
            assert rows["112"]["qualified"]
        if not (DIR/f"decision{h}.json").exists():
            break
        name = f"W{h}_s2-loop"
        step_tag, direct_tag = (f"w{h}-H{h}-H{b}" for b in (h-16, 64))
        assert {step_tag, direct_tag} <= set(ledgers)
        step, direct = load(step_tag), load(direct_tag)
        step_price = 141*math.log2(costs[name]/costs[f"W{h-16}_s2-loop"])
        price = 141*math.log2(costs[name]/costs[best])
        net = direct["elo"]-price
        passed = min(step["elo"]-12, step["elo"]-step_price, direct["ci95"][0], net) > 0
        if passed:
            eligible[name] = net
        rows[str(h)] = dict(step_gain=step["elo"], step_price=round(step_price, 2),
                            established=step["ci95"][0] > max(12, step_price), direct=direct["elo"],
                            price=round(price, 2), net=round(net, 2), qualified=passed)
        choice = max(eligible, key=eligible.get, default=None)
        assert load(f"decision{h}") == dict(estimates=rows, selected=choice)
        print(f"H{h}: incremental {step['elo']:+} vs {step_price:.2f} Elo speed cost; choice {choice}")


def marginal_gain(ledgers):
    """Exploratory change per 16 lanes, conditional on the trained players."""
    def scores(tag):
        data = gzip.decompress((DIR/f"{tag}.jsonl.gz").read_bytes())
        return {i: (a[0]+b[0])/2 for i, a, b in map(json.loads, data.splitlines())}

    a = scores("confirm-H80-H64")
    for h in (96, 112, 128):
        stage = "confirm" if h == 96 else f"w{h}"
        tag = f"{stage}-H{h}-H{h-16}"
        if tag not in ledgers:
            break
        b = scores(tag)
        assert len(a) == len(b) == 1024
        x, y = statistics.mean(a.values()), statistics.mean(b.values())
        # Delta method for a difference in log odds. W2 reuses starts;
        # W3 uses disjoint opening samples at each new width.
        sx, sy = (400/(math.log(10)*p*(1-p)) for p in (x, y))
        if h == 96:
            assert a.keys() == b.keys()
            variance = statistics.variance(sy*b[i]-sx*a[i] for i in a)
        else:
            assert a.keys().isdisjoint(b)
            variance = sy**2*statistics.variance(b.values()) + sx**2*statistics.variance(a.values())
        d = elo(y)-elo(x)
        half = 1.96*math.sqrt(variance/len(a))
        print(f"H{h} vs H{h-16} change in adjacent gain: {d:+.2f} [{d-half:+.2f}, {d+half:+.2f}]")
        a = b


def capacity(name):
    """Check timing and network allowance for the H96-equivalent sizing builds."""
    base = load("W96_s2-loop")["plus"]
    r = load(name)
    net, jit = r["net"], r["jit"]
    h = net["H"]
    assert r["name"] == name and f"ceiling-{h}-" in name
    assert net["duplicate"] == list(range(0, 96, 96//(h-96)))
    assert net["packed_bytes"] == net["rice_bytes"]+528+34*h
    limit = (base["net"]["resource_bytes"]+511)//512*512+base["jit"]["free"]
    assert r["limit"] == limit and r["headroom"] == limit-r["resource"] >= 0
    assert r["free"] == jit["free"] == r["headroom"]//512*512
    assert r["disk"] == jit["disk"] and r["tt"] == jit["tt_bytes"] == 2097152
    assert r["heap"] > 120*1024 and r["accelerators"] == (3 if h == 104 else 1)
    assert r["special"] == 17 and 0 < r["startup_ticks"] <= load("startup")["limit"]
    assert r["screen"] == base["screen"] and r["gate"]["bytes"] == 5634*h+16
    assert all(jit[k] == base["jit"][k] for k in ("rom", "maxplus"))
    for key, s in base["jit"]["suites"].items():
        assert all(jit["suites"][key][k] == s[k] for k in ("searches", "nodes", "trace"))
    for key in ("nodes", "ticks"):
        assert r["total"][key] == sum(jit["suites"][s][key] for s in ("ordinary", "late", "second"))
    assert r["total"]["nodes"] == base["total"]["nodes"]
    ratio = r["total"]["ticks"]/base["total"]["ticks"]
    assert r["overhead_pct"] == round(100*(ratio-1), 3) and r["price"] == round(141*math.log2(ratio), 2)
    budget = net["packed_bytes"]+r["headroom"]
    print(f'{name}: ~{budget:,} network bytes available, '
          f'{r["overhead_pct"]:+.3f}% time/count vs H96, {r["price"]:.2f} Elo')
    players = load("models")["players"]
    for seed in (1, 2):
        a, b = (players[f"W{w}_s{seed}-host"]["net"] for w in (80, 96))
        steps = (h-96)/16
        flat = b["packed_bytes"]+steps*(b["packed_bytes"]-a["packed_bytes"])
        # 736 input values per lane. Extrapolate Rice bits per value
        # separately from the linear head and biases, using unrounded sizes.
        rate = b["rice_bytes"]/96
        rising = 528+34*h+h*(rate+steps*(rate-a["rice_bytes"]/80))
        print(f"  s{seed} trend in bytes / bits per input: {flat:,.1f} / {rising:,.1f} B")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    for name, entry in participants().items():
        net = entry["net"]
        assert net["levels"] == 256 and net["lane_bound"] <= 8191
        assert net["phase_bound"] == max(net["k90t8_by_phase"]) < 28872 and max(net["raw_by_phase"]) < 28872
        assert net["packed_bytes"] == net["rice_bytes"]+528+34*net["H"]
        assert entry["gate"]["identical"] and entry["gate"]["searches"] == 199
        if net["H"] >= 112:
            assert net["median_rice_bytes"] >= net["rice_bytes"]
        if name.endswith("_s1-host") or net["H"] >= 112:
            header = gzip.decompress((DIR/(name.removesuffix("-host")+".nnue.gz")).read_bytes())
            table_audit.verify(header.decode(), net, entry["gate"])
    names = [p.name.removesuffix(".headers.gz") for p in sorted(DIR.glob("*.headers.gz"))]
    costs = {n: build(n) for n in names}
    best = min((k for k in costs if k.startswith("W64_s2-")), key=costs.get)
    print("H64 timing choice:", best)
    ledgers = [p.name.removesuffix(".jsonl.gz") for p in sorted(DIR.glob("*.jsonl.gz"))]
    count = sum(match(tag, best) for tag in ledgers)
    decisions(costs, best, ledgers)
    extension(costs, best, ledgers)
    if {"confirm-H80-H64", "confirm-H96-H80"} <= set(ledgers):
        marginal_gain(ledgers)
    for path in sorted(DIR.glob("ceiling-*.json")):
        capacity(path.stem)
    print(f"{count:,} archived games verified.")
