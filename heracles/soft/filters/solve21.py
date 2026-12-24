"""Select layouts, check a regenerated reference at every PC, then verify the final machine code."""
from pathlib import Path
import subprocess as sp
import tempfile

from traffic21 import (END, HERE, KEY, OUT, PLAYER, START, b, digest, lab, load, old_image, parent, pc_log)
import lower21 as lower
from words21 import encode, sha

TABLE = HERE.parents[2]/"third_party/minem/src/cycle_table.h"


def compile_checker(d):
    exe = d/"check"
    sp.run(["gcc", "-std=c99", "-O3", "-Wall", "-Wextra", "-Werror", "-I", TABLE.parent,
            HERE/"verify21.c", "-o", exe], check=True)
    return exe


def run(exe, code, data, proof=0):
    path = exe.with_suffix(".bin")
    path.write_bytes(code)
    text = ""
    for suite in data.values():
        rows = suite["rows"]
        text += str(len(rows))+"\n"+"".join(" ".join(map(str, row))+"\n" for row in rows)
    output = sp.check_output([exe, path, str(proof)], text=True, input=text)
    if proof < 0:
        return [list(map(int, row.split())) for row in output.splitlines()]
    cases, _, traces = output.partition("\n")
    log = {}
    chunks = traces.split("END\n")
    assert not chunks.pop()
    for s, trace in zip(data, chunks, strict=True):
        log[s] = {pc: [op, hits, clocks] for pc, op, hits, clocks in
                  (map(int, row.split()) for row in trace.splitlines())}
    return int(cases), log


def search(exe, data):
    old = old_image()[0][START:END]
    profile = pc_log()
    assert digest(TABLE) == profile["metadata"]["inputs"]["third_party/minem/src/cycle_table.h"]
    table, layouts = {}, {}
    for mode, settings, first, last in lower.designs(data):
        ops, labels = lower.relax(lower.build(mode, settings, first, last))
        code = encode(ops)
        assert labels[".mt_king"] == len(code)
        _, log = run(exe, code, data["suites"])
        suites = {}
        for s, rows in log.items():
            if mode == "old":
                assert code == old
                start = START+profile["start"]
                match = {int(pc)-start: v for pc, v in profile["suites"][s]["counts"].items()
                         if 0 <= int(pc)-start < len(old)}
                assert match == rows, (s, [(i, r, match.get(i)) for i, r in rows.items() if r != match.get(i)])
            suites[s] = dict(hits=sum(v[1] for v in rows.values()), clocks=sum(v[2] for v in rows.values()),
                             pcs=len(rows))
        cost = sum(v["clocks"] for v in suites.values())
        size = len(code)-len(old)
        assert size <= 64 or mode == "fixed"
        layouts.setdefault(mode, []).append([first, last, cost, size])
        if mode in table and (table[mode]["clocks"], table[mode]["growth"]) <= (cost, size):
            continue
        table[mode] = dict(settings=settings, first=first, hot_last=last, ops=ops, code=sha(code),
                           growth=size, clocks=cost, suites=suites)
    for mode, v in table.items():
        v["saved"] = round((table["old"]["clocks"]-v["clocks"])/lab.TICK, 3)
        print(mode, v["first"], v["hot_last"], v["growth"], v["clocks"], v["saved"], flush=True)
    return table, layouts


def solve(root):
    assert digest(root/"traffic.json") == lower.TRACE
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d = Path(tmp)
        src, _ = parent.extract(PLAYER, KEY, d/"source")
        exe = compile_checker(d)
        table, layouts = search(exe, load(root/"traffic.json"))
        cases, proof = None, {}
        for k in ("old", *lower.ARMS):
            bytecode = encode(table[k]["ops"])
            n, _ = run(exe, bytecode, {}, 1 if k in ("old", "bytes") else 2)
            assert n > 0 and (not cases or n == cases)
            cases = proof[k] = n
            print(k, "machine cases", n, flush=True)
        # A fast arm without a discharge proof drops an empty EP emission.
        split = table["split"]["ops"]
        normal = run(exe, encode(split), {}, -1)
        bad = ["moveq #0,%d1" if op == "tst.b %d3" else op for op in split]
        # Force each entry to its fast arm regardless of layout. The
        # replacement assignments only touch the scratch register.
        for j, op in enumerate(split):
            if op == "tst.b %d3":
                branch, label = split[j+1].split()
                if label.endswith("fast"):
                    bad[j+1] = "bra "+label
                else:
                    assert label.endswith("general")
                    bad[j+1] = "moveq #0,%d1"
        failures = run(exe, encode(lower.relax(bad)[0]), {}, -1)
        assert len(normal) == 2 and failures == [[*row[:3], 0] for row in normal] and all(r[-1] for r in normal)
        return dict(cut=lower.cut(src), arms={k: table[k] for k in lower.ARMS},
                    models={k: v for k, v in table.items() if k not in lower.ARMS},
                    layouts=layouts, proof=proof, drop_exit=failures)


if __name__ == "__main__":
    b.weave.guarded()
    print("Dropped EP counterexamples", solve(OUT)["drop_exit"])
