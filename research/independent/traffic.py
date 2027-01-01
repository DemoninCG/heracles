"""Trace real uses of a family prediction without changing play.
Recreate both colors of the first four archived pairs in each named match.
Count uses even on re-searches; the same move can consume more than once.
"""
import json
from pathlib import Path
import subprocess
import sys
from collections import Counter

from ledger import rows, BOOKS, R

BIG = R / "bigdata"
OUT = Path(__file__).parent.resolve() / "build"
sys.path.insert(0, str(BIG))
import joint_family_play as driver


def replace(c, a, b):
    assert c.count(a) == 1, a
    return c.replace(a, b)


def build():
    OUT.mkdir(exist_ok=True)
    inc = (BIG / "build/famv2_search.inc").read_text()
    inc = replace(inc, "if (frontier && ply && g_pred[ply-1] != NO_EVAL)\n        return",
                  "if (frontier && ply && g_pred[ply-1] != NO_EVAL && consumed(ply-1, 0))\n        return")
    inc = replace(inc, "g_pred[ply-1] != NO_EVAL ? -g_pred[ply-1] : eval_position(b)",
                  "g_pred[ply-1] != NO_EVAL && consumed(ply-1, 1) ? -g_pred[ply-1] : eval_position(b)")
    (OUT / "traffic.inc").write_text(inc)
    c = replace(driver.DRIVER_C, '#include "famv2_search.inc"', '#include "traffic.inc"')
    c = replace(c, "static int lazy_see_cb(", """
static unsigned long long moves, calls, lazy, warm, inactive, via_q, via_main, used, again, available;
static int hits[MAX_PLY+8];
static bool consumed(int ply, int main_node) {
    if (main_node) via_main++; else via_q++;
    if (!hits[ply]++) used++;
    else if (hits[ply] == 2) again++;
    return true;
}
static int lazy_see_cb(""")
    c = replace(c, "return see_ge(sc->b", "lazy++; return see_ge(sc->b")
    c = replace(c, "    ++g_pol_calls;", """    ++g_pol_calls;
    ++calls; moves += list->count;
    hits[ply] = 0;
    if (!b->acc) ++inactive;
    if (cached_eval(b) != NO_EVAL) ++warm;""")
    c = replace(c, "    if (!count) return;", "    available += count;\n    if (!count) return;")
    c = replace(c, 'if (!strncmp(input, "quit", 4)) break;',
                r'''if (!strncmp(input, "quit", 4)) {
        printf("[%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu]\n",
            calls,moves,available,lazy,warm,inactive,via_q,via_main,used,again);
        break;
    }''')
    (OUT / "traffic.c").write_text(c)
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
                    "-I", BIG / "build", "-I", R / "simple", "-I", R.parent / "heracles/engine",
                    "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31", "-c", OUT / "traffic.c",
                    "-o", OUT / "traffic.o"], check=True)
    driver.EXE = OUT / "traffic.exe"
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "traffic.o",
                    *(BIG / f"build/{s}.o" for s in ("jf_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    "-o", driver.EXE], check=True)


def trace(name):
    starts = {s["id"]: s["fen"] for s in rows(BOOKS["referee/starts"])}
    data = rows(BIG / f"matches/{name}.jsonl.gz")
    header = next(data)
    p = driver.spawn("none", header["cap"], header["policy"], BIG / "models/Joint_K16_H36.jfam")
    totals = Counter()
    try:
        for _ in range(4):
            r = next(data)
            fen = starts[r["id"]]
            for c, g in enumerate(r["games"]):
                assert driver.ask(p, "new") == "ready"
                line = []
                for k, t in enumerate(g[2]):
                    if k % 2 == c:
                        reply = driver.ask(p, fen + ("\t"+" ".join(line) if line else ""))
                        assert json.loads(reply) == t, (r["id"], k, reply, t)
                        totals.update(turns=1, calls=t[4])
                    line.append(t[0])
        v = json.loads(driver.ask(p, "quit"))
        assert v[0] == totals["calls"]
        print(name, totals["turns"], "replayed moves", v[0], "families")
        print("rates", {k: round(n/v[0], 4) for k, n in zip(
            "moves plain lazySEE cached no_acc Q main any_use multiple_uses".split(), v[1:])})
    finally:
        p.kill()
        p.wait()


if __name__ == "__main__":
    build()
    for tag in ("JFH36_D1_PR68k_65k", "JFH36_D2_RCS_PR68k_65k"):
        trace(tag)
