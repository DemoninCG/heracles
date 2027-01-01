"""How often does RAM1C touch its tables, and what would that cost a 68000?

    python -B research/referee/ramcost.py

Counts are measured on the host at 65k counts. Clocks are textbook 68000
timings for straightforward code, written out below, not a measurement of a
port. The one measured reference is C4 (heracles/review/measurement/v34): two
extra non-pawn tables, read in main search only, cost 6.93% more time.
"""

import gzip
import json
import subprocess

from make import BIG, ENGINE, OUT as BUILD, SIMPLE, patch

OUT = BUILD / "counted"     # its instrumented history file must not shadow the original
NAMES = ["corrected", "learned", "sorted lists", "sorted quiets", "rewarded quiets", "moves made"]


def build():
    built = BIG / "build"
    OUT.mkdir(exist_ok=True)
    (OUT / "ramhist_history.inc").write_text(patch((built / "ramhist_history.inc").read_text(encoding="utf8"), [
        ("extern int g_ram_mode;\nstatic struct {", "extern int g_ram_mode;\nextern unsigned long long g_n[6];\nstatic struct {"),
        ("    int us = b->side;\n    int pcv", "    ++g_n[0];\n    int us = b->side;\n    int pcv"),
        ("    int us = b->side;\n    int bonus", "    ++g_n[1];\n    int us = b->side;\n    int bonus"),
        ("    int positive = 0, negative = list->count;", "    ++g_n[2]; g_n[3] += list->count;\n    int positive = 0, negative = list->count;"),
        ("        int cb = bonus * T_CONTB / 4;", "        ++g_n[4];\n        int cb = bonus * T_CONTB / 4;"),
    ]), encoding="utf8")
    text = patch((built.parent / "play_policy68k.c").read_text(encoding="utf8"), [
        ("static bool g_has_pol = false;", "static bool g_has_pol = false;\nunsigned long long g_n[6];"),
        ('#include "pol68k_search.inc"', '#define make_move(b, m, u) (++g_n[5], make_move(b, m, u))\n#include "pol68k_search.inc"\n#undef make_move'),
        ('        if (!strncmp(input, "quit", 4)) break;',
         '        if (!strncmp(input, "quit", 4)) {\n            for (int i = 0; i < 6; ++i) printf("%llu ", g_n[i]);\n            break;\n        }'),
    ])
    (OUT / "ramcost.c").write_text(text, encoding="utf8")
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-w", "-I", OUT, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "ramcost.c", "-o", OUT / "ramcost.o"], check=True)
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "ramcost.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    "-o", OUT / "ramcost.exe"], check=True)


def main():
    build()
    from make import ROOT
    with gzip.open(ROOT / "research/live/matches/screen.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f]
    with gzip.open(BIG / "matches/TB4_RAM1C_65k.jsonl.gz", "rt") as f:
        rows = [json.loads(s) for s in f][1:9]
    p = subprocess.Popen([OUT / "ramcost.exe", "none", "65536", "H+RC"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
    p.stdout.readline()
    counts = 0
    for r in rows:
        p.stdin.write("new\n")
        p.stdin.flush()
        p.stdout.readline()
        line = []
        for i, t in enumerate(r["games"][0][2]):
            if i % 2 == 0:
                p.stdin.write(fens[r["id"]]+("\t"+" ".join(line) if line else "")+"\n")
                p.stdin.flush()
                counts += json.loads(p.stdout.readline())[3]
            line.append(t[0])
    p.stdin.write("quit\n")
    p.stdin.flush()
    n = [int(v)/counts for v in p.stdout.read().split()]
    for name, v in zip(NAMES, n):
        print(f"{name:16s} {v:.4f} per count")
    corrected, learned, _, quiets, rewarded, made = n
    # Three extra keys (minor, White and Black non-pawns): copy them to the next ply, 3 move.w (d,An),(d,An) at 20;
    # the mover's from and to enter one color key always and the minor key often: two indexed eor-by-register pairs
    # at about 2*(14+4) plus index formation 2*12, times 1.6 tables; captures add about a third of that.
    keys = 3*20 + 1.6*60*1.33
    # Four cells found from keys, each (d,An)->Dn 12, side offset and index 8, read 14; two pair cells from stacked
    # destinations, 12 + shift 14 + eor 4 + mask 8 + read 14, one test 12; three weights by MULS at about 46, adds, scale, clamp 60.
    # 3.6 already reads its pawn and pair cells in main search, about 110 clocks at each main evaluation.
    read = 4*34 + 2*64 + 3*46 + 60
    # Six decays at about 150 (read, MULS 50, SWAP, add, write), against two today.
    learn = 6*150 - 2*150 + 6*30
    # A third probe per quiet, 17-bit instead of 16-bit indexes, and the multiply that replaces a shift.
    order = 34+16+50
    reward = 150
    parts = {"key upkeep": made*keys, "reads": corrected*read, "learning": learned*learn,
             "ordering": quiets*order, "history updates": rewarded*reward}
    total = sum(parts.values())
    for k, v in parts.items():
        print(f"{k:16s} {v:6.0f} clocks/count  {100*v/8284.74:.1f}%")
    print(f"{'total':16s} {total:6.0f} clocks/count  {100*total/8284.74:.1f}%, less about 1% for the reads 3.6 already makes")


if __name__ == "__main__":
    main()
