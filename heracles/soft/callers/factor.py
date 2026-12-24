"""Learn caller group prices from diagonals; predict held-out mixed assignments."""
from collections import Counter
from contextlib import closing
import gzip
import json
from pathlib import Path
import re
import sys
import tempfile
import time

import weave
from weave import (CALLERS, CHOICES, DIAGONAL, HERE, OUT, PLAYER, assemble, digest, enabled, fixed,
                   folder, init, lab, load, lower, ports, read, save, trio)
import observe
import delta
import economy

AB, Q, ROOT = CALLERS
SUBSETS = tuple(lab.PANEL)
PIN = dict(ordinary="73be9575db57742995fd8a3bed6a597999cae37444ddb08fe3aa84dea58d357e",
           late="28d2d3b7ec2fcce269481c71198d0a5a649bb8212cef7fa086b0079b79701368",
           second="124a096ec1a07b105df46ca952662d6b1c555f9955be1c4092d1e26a8574c543")
FILES = ("plan.md", "weave.py", "factor.py", "price_callers.py", "trial.py")
CALL = re.compile(r"(?:bsr[swl]?|jmp|jsr) [a-f\d]+ <(\w+)>")


def protocol():
    return dict(p7=trio.HASH, p8=ports.HASH, files={p: digest(HERE/p) for p in FILES},
                observer=digest(observe.HERE/"observe.py"), traces=PIN)


def short():
    probe = assemble.OUT/(PLAYER+"-p1-P7-trio")/"probe"
    assert digest(probe) == read(trio, PLAYER+"-trio-panel")["panel"]["host"]
    for s, n, lines in lab.panel():
        assert not n % 8
        rows = lab.bench.trace(probe, n//8, lines)
        assert lab.hash_rows(rows) == PIN[s]
        yield s, n//8, lines, rows


def capture(d, exe, meta, build):
    """Read only executing PCs from the observer, including the public pads."""
    code, _ = observe.sweep.dump(d)
    index = {a: (s, text) for a, s, text in code}
    assert len(index) == len(code)
    lo, hi = min(index), max(index)
    pcs = {name: lab.binary(d, name)[0] for name in CHOICES}
    # Match the opcodes for the stack adapter before invoicing its loads.
    pads = {}
    for name, pc in pcs.items():
        info = read(ports, "design")["reports"]["three"][name]
        ops = info["arguments"]
        costs = []
        for i, op in enumerate(ops):
            m = re.fullmatch(r"move\.([wl]) (\d+)\(%sp\),(%[ad]\d)", op)
            assert m
            op = "movea" if m[3][1] == "a" else "move"
            assert index[pc+4*i] == (name, f"{op}{m[1]} %sp@({m[2]}),{m[3]}"), index[pc+4*i]
            costs.append(16 if m[1] == "l" else 12)
        pads[name] = dict(pc=pc, costs=costs)
    seen, suites = {}, {}
    assert build["disk"] == digest(d/"mac.dsk") and build["application"] == lab.bench.application(d)
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), maxplus_path=str(exe), core="interp")) as w:
        assert w.tt_bytes == 2097152
        origins = observe.origin(w, d)
        common = pcs["see_ge"]+4*len(pads["see_ge"]["costs"])
        for s, limit, lines, rows in short():
            lab.bench.guest.REF[s] = rows
            assert w._cmd("OBSERVE") == "@@ OK"
            ticks = lab.bench.guest.drive(w, s, limit, lines)
            result = w._cmd("COUNTS").split()
            assert result[0] == "@@"
            raw = {a: (op, n, t) for a, op, n, t in (map(int, v.split(":")) for v in result[1:])}
            slide, = (b for b in origins if b+common in raw)
            counts = {a-slide: v for a, v in raw.items() if lo <= a-slide <= hi}
            missing = sorted(counts.keys()-index.keys())
            for pc, (op, n, t) in counts.items():
                if pc in index:
                    assert seen.setdefault(pc, [*index[pc], op])[-1] == op
            suites[s] = dict(limit=limit, lines=lab.hash_rows(lines), trace=lab.hash_rows(rows),
                             nodes=sum(int(row.split()[-1]) for row in rows), ticks=ticks, live=slide,
                             counts=counts, unmatched=missing, clocks=sum(t for _, _, t in counts.values()))
    return dict(player=PLAYER, metadata=meta, disk=build["disk"], pads=pads, suites=suites, code=seen)


def prices(key, record):
    code = economy.identify(record)
    # Two inlined move-legality loops hoist the public undo address.
    # Neither is a selected call expression, even the one inside search_go.
    indirect = {}
    for caller in ("move_from_str", ROOT):
        rows = [(pc, text) for pc, (s, text, _) in code.items() if s == caller]
        loads = [pc for pc, text in rows if text == f"lea {record['pads']['unmake_move']['pc']:x} <unmake_move>,%a4"]
        targets = [pc for pc, text in rows if text == "jsr %a4@"]
        if targets:
            assert len(loads) == len(targets) == 1
            indirect[targets[0]] = loads[0]
    results = {}
    for suite in SUBSETS:
        r = record["suites"][suite]
        assert r["trace"] == PIN[suite]
        hits = {int(k): v for k, v in r["counts"].items()}
        own, calls, extra = Counter(), Counter(), Counter()
        for pc, (op, n, c) in hits.items():
            s, text, expected = code[pc]
            assert op == expected
            economy.budget(pc, op, n, c)
            own[s if s in (AB, Q) else "other"] += c
            if pc in indirect:
                assert indirect[pc] in hits
                calls[s+".indirect/unmake_move"] += n
                extra["unmake_move"] += n
            m = CALL.fullmatch(text)
            if m and (name := m[1].removeprefix(lower.PREFIX)) in CHOICES:
                private = m[1] != name
                if s in CALLERS:
                    assert private == enabled(key, s, name)
                else:
                    assert not private
                calls[s+"/"+name] += n
                if not private:
                    extra[name] += n
        assert sum(own.values()) == r["clocks"]
        billed = own.copy()
        pads = {}
        for name, pad in record["pads"].items():
            start = pad["pc"]
            # The public entry is a straight-line run of four-byte loads.
            # Both public and private callers execute the common first op.
            for i, price in enumerate(pad["costs"]):
                op, n, c = hits.get(start+4*i, (0, 0, 0))
                assert n == extra[name] and c == n*price, (name, i, n, extra[name], price, c)
            total = sum(n for token, n in calls.items() if token.endswith("/"+name))
            assert hits[start+4*len(pad["costs"])][1] == total, (name, calls, start)
            pads[name] = dict(public=extra[name], total=total)
            for caller in (AB, Q):
                if not enabled(key, caller, name):
                    charge = calls[caller+"/"+name]*sum(pad["costs"])
                    billed[caller] += charge
                    billed["other"] -= charge
        assert sum(billed.values()) == r["clocks"] and min(billed.values()) > 0
        results[suite] = dict(self=dict(own), billed=dict(billed), calls=dict(calls), pads=pads)
    return results


def collect(keys):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        cwd = Path(tmp)
        meta = observe.build(cwd)
        for k in keys:
            d = folder(PLAYER, k)
            built = load(d/"built.json")
            start = time.monotonic()
            path = d/"short.json.gz"
            if not path.exists():
                r = capture(d, cwd/"maxplus", meta, built["build"])
                path.write_bytes(gzip.compress(json.dumps(r, separators=(",", ":")).encode(), mtime=0))
            r = delta.unpack(path)
            assert r["metadata"] == meta and r["disk"] == built["build"]["disk"]
            economy.validate(d, r)
            costs = prices(k, r)
            result = dict(prices=costs, profile=digest(path), build=digest(d/"built.json"))
            if not (d/"prices.json").exists():
                save(d/"prices.json", dict(result, wall=time.monotonic()-start))
            row = load(d/"prices.json")
            assert row == dict(result, wall=row["wall"])
            print(k, {s: sum(v["billed"][s] for v in costs.values()) for s in (AB, Q, "other")},
                  round(row["wall"], 2), flush=True)


def predict(built, data):
    """One vector per caller group, one constant for everyone else."""
    assert set(built) == set(data) == set(DIAGONAL)
    ref = data["00"]
    for k in DIAGONAL:
        for s in SUBSETS:
            assert data[k][s]["calls"] == ref[s]["calls"], (k, s)
    def size(k, f):
        return built[k]["links"]["body"][f]["size"]
    fixed_bytes = built["00"]["build"]["bytes"]-size("00", AB)-size("00", Q)
    def term(k, s, f):
        return data[k][s]["billed"][f]
    def independent(mask, s, f):
        start = term("00", s, f)
        return start+sum(term(str(b)*2, s, f)-start for b in (1, 2, 4) if mask & b)
    predicted = {}
    for i in range(8):
        for j in range(8):
            key = f"{i}{j}"
            a, b = key[0]*2, key[1]*2
            subsets = {s: {AB: term(a, s, AB), Q: term(b, s, Q), "other": term("00", s, "other")}
                       for s in SUBSETS}
            gross = sum(sum(v.values()) for v in subsets.values())
            add = sum(independent(i, s, AB)+independent(j, s, Q)+term("00", s, "other") for s in SUBSETS)
            predicted[key] = dict(clocks=gross, additive=add, subsets=subsets,
                                  bytes=fixed_bytes+size(a, AB)+size(b, Q))
    def order(k, f="clocks"):
        return predicted[k][f], predicted[k]["bytes"], k
    mixed = sorted((k for k in predicted if k not in DIAGONAL), key=order)
    diagonal = sorted(DIAGONAL, key=order)
    tests = list(dict.fromkeys((mixed[0], mixed[-1], "25", "52")))
    return dict(predicted=predicted, diagonal=diagonal, tests=tests,
                best=min(predicted, key=order), additive=min(predicted, key=lambda k: order(k, "additive")))


def lock():
    plans, observed = {}, {}
    for k in DIAGONAL:
        d = folder(PLAYER, k)
        plans[k] = load(d/"built.json")
        observed[k] = load(d/"prices.json")["prices"]
    r = predict(plans, observed)
    keys = {k: digest(folder(PLAYER, k)/"prices.json") for k in DIAGONAL}
    return fixed(OUT/"prediction.json", dict(r, inputs=keys, protocol=digest(OUT/"protocol.json")))


def verify(prediction, builds, observations):
    results = {}
    for key in [*DIAGONAL, *prediction["tests"]]:
        expect = prediction["predicted"][key]
        actual = observations[key]
        hits = {s: builds[key]["links"]["body"][s] == builds[key[i]*2]["links"]["body"][s]
                for i, s in enumerate((AB, Q))}
        errors = {}
        for suite in SUBSETS:
            assert actual[suite]["calls"] == observations["00"][suite]["calls"]
            errors[suite] = {s: actual[suite]["billed"][s]-v for s, v in expect["subsets"][suite].items()}
        exact = all(hits.values()) and all(not e[s] for s in (AB, Q) for e in errors.values())
        results[key] = dict(hits=hits, exact=exact, residuals=errors,
                            bytes=builds[key]["build"]["bytes"]-expect["bytes"])
    return results


def run():
    init()
    fixed(OUT/"protocol.json", protocol())
    weave.check_source(PLAYER, DIAGONAL)
    weave.challenge(PLAYER)
    for k in DIAGONAL:
        weave.build(PLAYER, k)
    collect(DIAGONAL)
    choice = lock()
    print({k: choice[k] for k in ("diagonal", "best", "additive", "tests")}, flush=True)
    weave.check_source(PLAYER, choice["tests"])
    for k in choice["tests"]:
        weave.build(PLAYER, k)
    collect(choice["tests"])
    keys = [*DIAGONAL, *choice["tests"]]
    result = verify(choice, {k: load(folder(PLAYER, k)/"built.json") for k in keys},
                    {k: load(folder(PLAYER, k)/"prices.json")["prices"] for k in keys})
    fixed(OUT/"held-out.json", result)
    for k in keys:
        print(k, result[k], flush=True)


if __name__ == "__main__":
    assert not sys.argv[1:]
    run()
