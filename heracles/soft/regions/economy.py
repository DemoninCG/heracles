"""Bound the gross prices of specific rewrites on executing instructions only."""
from collections import Counter, defaultdict
import gzip
import json
import re
import sys

from observe import HERE, OUT, P3, PLAYER, WIDE, base, digest, guarded, lab, load, save

LOCAL = re.compile(r"%fp@\((-\d+)\)")
COPY = re.compile(r"movea?([bwl]) (?:(%fp@\(-\d+\)),%[ad][0-7]|%[ad][0-7],(%fp@\(-\d+\)))$")
SUITES = tuple(lab.PANEL)
# H64 was collected before moving the per-PC range check here, so that
# rejected measurements would still be available for diagnosis.
ORIGINAL = "63112ba7fa2c3367c72bc7d379766e47b4933a97567c055744598389999fd587"


def budget(pc, op, n, c):
    # The stock generated table has zero taken cost for five even
    # Bcc.s displacements. Keep raw charges, never normalize these
    # to four. Independently check the table and sensitivity in branch.py.
    if op in (0x6216, 0x6286, 0x62b0, 0x6e20, 0x6e92):
        assert n > 0 and 0 <= c <= 8*n and c % 8 == 0, (hex(pc), hex(op), n, c)
    else:
        assert n > 0 and 4*n <= c <= 200*n, (hex(pc), hex(op), n, c)


def identify(record):
    code = {int(k): (s, t, op) for k, (s, t, op) in record["code"].items()}
    # The disassembler followed the inline jump table as instructions.
    # Identify the two live opcodes missed when it lost synchronization.
    for r in record["suites"].values():
        missing = r["unmatched"]
        if not missing:
            continue
        a, b = missing
        if record["player"] == WIDE:
            assert (a, b) == (0x85a6, 0x85a8)
            assert code[b+2][:2] == ("board_set_fen", "addib #-98,%d0")
            symbol = "board_set_fen"
            gap = ((a, 0x7001, 4, "moveq #1,%d0"), (b, 0x6066, 10, "bras 8610"))
        else:
            assert b == a+8 and code[b+2][0] == "ab_entry" and code[b+2][1].startswith("addl %d0,")
            symbol = "ab_entry"
            gap = ((a, 0x13fc, 20, "counter refill"), (b, 0x7040, 4, "counter refill"))
        for pc, op, price, ins in gap:
            actual, n, c = r["counts"][str(pc)]
            assert actual == op and n*price == c
            code[pc] = symbol, ins, op
    return code


def dispatch(code):
    """Recognize indexed PC dispatch plus its immediately contiguous index producer."""
    candidates = []
    for pc, (sym, text, _) in sorted(code.items()):
        m = re.fullmatch(r"jmp %pc@\([0-9a-f]+ <[^>]+>,(%d\d):w\)", text)
        if not m or not all(pc+i in code for i in (-8, -6, -4)):
            continue
        d = m[1]
        prepare = [code[pc+i][1] for i in (-8, -6, -4)]
        if (re.fullmatch(r"movel %d\d,"+d, prepare[0]) and prepare[1] == f"addl {d},{d}"
                and re.fullmatch(r"movew %a\d@\(0,"+d+":l\\),"+d, prepare[2])):
            candidates.append((sym, [pc+i for i in (-8, -6, -4, 0)]))
    return candidates


def prices(record, first):
    player = record["player"]
    assert record["disk"] == base(player)[0]["jit"]["disk"]
    assert record["metadata"]["instrument"] in (ORIGINAL, digest(HERE/"observe.py"))
    code = identify(record)
    jumps = dispatch(code)
    groups = defaultdict(Counter)
    calls = defaultdict(Counter)
    frame = defaultdict(Counter)
    gross = defaultdict(Counter)
    totals = {}
    for suite in SUITES:
        r = record["suites"][suite]
        assert r["trace"] == base(player)[1]["suites"][suite]["trace"]
        counts = {int(k): v for k, v in r["counts"].items()}
        assert sum(c for op, n, c in counts.values()) == r["clocks"]
        totals[suite] = r["ticks"]*lab.TICK
        for pc, (op, n, c) in counts.items():
            sym, ins, expected = code[pc]
            assert op == expected
            budget(pc, op, n, c)
            gross[sym][suite] += c
            if ins.startswith(("jsr ", "bsr")):
                groups["call/"+sym][suite] += c
            if ins.startswith("moveml ") and ("%sp@-" in ins or "%sp@+" in ins or ins.startswith("moveml %fp@(")):
                groups["preserve/"+sym][suite] += c
            if ins.startswith(("linkw ", "unlk ")):
                groups["link/"+sym][suite] += c
            if local := COPY.fullmatch(ins):
                key = sym+"/"+LOCAL.search(ins)[1]
                # Pure transfers between Dn/An and d16(FP). Price the
                # existing instruction minus an explicit register copy.
                assert c >= n*4
                frame[key][suite] += n
                groups["slot/"+key][suite] += c-4*n
                groups["transfers/"+sym][suite] += c-4*n
            if any("<"+s+">" in ins for s in ("g_tt", "g_mask")):
                groups["bases/tt"][suite] += c
                if "<g_mask>" in ins:
                    calls["tt/"+sym][suite] += n
            if ins.startswith("dbf "):
                groups["loop/"+sym][suite] += c
        for sym, pcs in jumps:
            executions = [counts.get(pc, [0, 0, 0])[1] for pc in pcs]
            assert len(set(executions)) == 1
            k = sym+"/"+hex(pcs[-1])
            calls["dispatch/"+k][suite] += executions[0]
            groups["dispatch/"+k][suite] += sum(counts.get(pc, [0, 0, 0])[2] for pc in pcs)
        if first is not None:
            routes = sum(map(Counter, first["suites"][suite]), Counter())
            assert groups["preserve/see_ge"][suite] == (routes["calls"]-routes["castle"])*196
            for path in ("free", "none", "pawn_stop", "price_stop"):
                groups["first/"+path][suite] += 196*routes[path]
            q = load(HERE.parent/"paths/evidence/demand.json")["stats"][suite]
            assert routes["calls"] == q["see"] and routes["free"] == q["free"]
            assert sum(c[suite] for k, c in calls.items() if k in ("tt/q_entry", "tt/ab_entry", "tt/search_go")) == q["probes"]
            assert calls["tt/imprint"][suite] == q["writes"]

    def items(prices):
        result = []
        for k, v in prices.items():
            clocks = sum(v.values())
            shares = [round(100*v[s]/totals[s], 6) for s in SUITES]
            result.append(dict(site=k, clocks=clocks, per=[v[s] for s in SUITES],
                               pct=round(100*clocks/sum(totals.values()), 6), worst=min(shares)))
        return sorted(result, key=lambda r: (-r["clocks"], r["site"]))
    ranked = items(groups)
    return dict(player=player, denominator=totals, engine=items(gross), parts=ranked,
                sites={k: [v[s] for s in SUITES] for k, v in sorted(calls.items())},
                frames={k: [v[s] for s in SUITES] for k, v in sorted(frame.items())},
                dispatch=[dict(symbol=s, pcs=pcs, instructions=[code[pc][1] for pc in pcs]) for s, pcs in jumps])


def validate(folder, record):
    """Cross-check every reached opcode against the linked segment, including gaps."""
    import subprocess as sp
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    section, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
                if " .code00002 " in s]
    shift = int(section[5], 16)-int(section[3], 16)
    raw = elf.read_bytes()
    for pc, (symbol, text, op) in identify(record).items():
        i = shift+pc
        assert raw[i:i+2] == op.to_bytes(2, "big"), (hex(pc), text)
        if op == 0x13fc and text == "counter refill":
            assert raw[i+2:i+4] == b"\x00\x40"


if __name__ == "__main__":
    guarded()
    assert sys.argv[1:] in (["64"], ["112"])
    player = PLAYER if sys.argv[1] == "64" else WIDE
    path = OUT/(player+"-pc.json.gz")
    data = json.loads(gzip.decompress(path.read_bytes()))
    validate(P3/(player+"-p1-P3-base"), data)
    result = prices(data, load(OUT/"first.json") if player == PLAYER else None)
    print(result["dispatch"], result["sites"])
    for k in ("engine", "parts"):
        print(k, [(r["site"], r["clocks"], r["pct"], r["worst"]) for r in result[k][:18]])
    save(OUT/(player+"-economy.json"), dict(data=digest(path), **result))
