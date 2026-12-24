"""Measure dynamic use and check the actual linked entry contracts."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from pilot import (HERE, LAB, OUT, PLAYER, base, baseline, checks, digest,
                   edit, init, lab, save, sweep)

PATHS = ("main", "q_tt", "q_list")
FIELDS = "calls checked king ep castle promo capture q_direct q_see illegal gives direct".split()
FIELDS += [role+"_"+k for role in ("own", "enemy") for k in "ask pawn pieces mask match ray".split()]
FIELDS += ["enemy_ordinary", "own_ordinary", "considered", "tt"]


def install(engine):
    search = engine/"search.c"
    board = engine/"board.c"
    before, after = (HERE/"count.c").read_text().split("static int l1_make")
    board.write_text(board.read_text().replace('#include "board.h"', '#include "board.h"\n#include <stdlib.h>\n'+
                     before+'\nstatic int l1_path = -1;'))
    edit(board, "            if (is_square_attacked(b, ksq, them)) {", """
            if (l1_path >= 0) {
                unsigned *row = l1[l1_path];
                row[25] += !in_chk && pt != PT_KING && fl != MF_EP;
                if (l1_attack(b, ksq, them, row+12) != !!is_square_attacked(b, ksq, them)) abort();
            }
            if (is_square_attacked(b, ksq, them)) {""")
    after = after.replace("int mk = make_move_search(b, m, u, in_chk);",
                          "l1_path = path; int mk = make_move_search(b, m, u, in_chk); l1_path = -1;")
    search.write_text("static int l1_make"+after+"\n"+search.read_text())
    for i, args in enumerate(("m, &u, in_chk", "tt_move, &u, 0", "m, &u, q_in_chk")):
        edit(search, "sint mk = make_move_search(b, "+args+");",
             f"sint mk = l1_make(b, {args}, {i});")
    for i, site in enumerate(("sint is_tact = MV_IS_TACTICAL(m);", "sint ok_tt = 1;",
                              "if (!q_in_chk && m == tt_move) continue;")):
        edit(search, site, f"++l1[{i}][26]; "+site)
    edit(search, "sint mk = l1_make(b, m, &u, in_chk, 0);",
         "l1[0][27] += m == tt_move; sint mk = l1_make(b, m, &u, in_chk, 0);")


def observe(src, panel):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        install(shutil.copytree(src/"engine", root/"engine"))
        probe = root/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        edit(probe, "    tt_free();", f"""
    for (int i=0; i<3; ++i) for (int j=0; j<{len(FIELDS)}; ++j)
        fprintf(stderr, "%u ", l1[i][j]);
    tt_free();""")
        exe = root/"observe"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *panel["build"]["flags"],
                "-I", root/"engine", probe, "-o", exe], check=True)
        stats = {}
        for key, n, lines in lab.panel():
            r = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            assert lab.hash_rows(r.stdout.splitlines()) == panel["suites"][key]["trace"]
            values = iter(map(int, r.stderr.split()))
            stats[key] = {p: {k: next(values) for k in FIELDS} for p in PATHS}
            assert next(values, None) is None
        return stats


def links(path):
    rows, _ = sweep.dump(path)
    calls = {}
    for s in ("make_move_search", "is_square_attacked"):
        calls[s] = [[[hex(a), sym, op] for a, sym, op in rows[i-8:i+3]]
                    for i, (pc, name, t) in enumerate(rows)
                    if name in ("ab_entry", "q_entry", "make_move_fast")
                    and t.startswith("jsr ") and t.endswith(" <"+s+">")]
    assert list(map(len, calls.values())) == [7, 2]
    for window in calls["is_square_attacked"]:
        assert [x[-1] for x in window[5:8]] == [f"movel %{r},%sp@-" for r in ("d1", "d6", "a5")]
        assert window[9][-1] == "lea %sp@(12),%sp"
    signatures = {s: checks.normalized(path, s) for s in (*calls, "make_move_fast", "unmake_move")}
    return dict(sites=calls, routines=signatures)


def price(stats, panel):
    counts = {p: sum((Counter(row[p]) for row in stats.values()), Counter()) for p in PATHS}
    c = sum(counts.values(), Counter())
    assert c["calls"] >= c["own_ask"] >= c["illegal"]
    assert c["gives"] >= c["direct"] and c["enemy_ask"]+c["direct"] <= c["calls"]-c["illegal"]
    # A deliberately generous bound: every move could supply all three,
    # including the paths where we see no surviving decode at the actual call.
    # MOVEQ; MOVE.B d16(An); ANDI.W for each square; MOVEQ and indexed MOVE.B.
    decode = 2*(4+12+8)+4+14
    # Attack setup: three pushes, stack pop, four argument setup instructions.
    # Ignore possible JSR/RTS elimination, count MOVEM only after pawn misses.
    n = c["own_ask"]+c["enemy_ask"]
    deep = n-c["own_pawn"]-c["enemy_pawn"]
    clocks = dict(decode_all=decode*c["calls"], decode_main=decode*counts["main"]["calls"],
                  attack_args=n*(3*12+8+16+12+12+8), attack_saves=deep*(48+52))
    return dict(counts=counts, all=c, clocks=clocks, panel_clocks=lab.TICK*panel["ticks"],
                pct={k: round(100*v/(lab.TICK*panel["ticks"]), 6) for k, v in clocks.items()})


if __name__ == "__main__":
    init()
    _, panel = base(PLAYER)
    path = baseline(PLAYER)
    linked = links(path)
    stats = observe(path/"heracles", panel)
    costs = price(stats, panel)
    print(costs)
    save(OUT/"traffic.json", dict(linked=linked, stats=stats, price=costs,
                                 source=digest(HERE/"count.c"), panel=panel))
