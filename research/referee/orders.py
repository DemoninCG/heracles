"""How good is each quiet ordering at the nodes where a policy would run?

    python -B research/referee/orders.py [games]

Replays one side of published games with 3.6's search at 16k counts. At one in
eight of the nodes a policy would sort, every method orders the same list, and
the oracle's own values say what its first move and best of its first three
give up. By construction the oracle scores zero. The search itself is 3.6's
throughout, so all methods see the same nodes and the same learned history.
"""

import gzip
import json
import subprocess
import sys

import numpy as np

from make import BIG, ENGINE, HERE, OUT, ROOT, SIMPLE, patch
from match import POLICY, TEACHER

NAMES = ["history", "blend", "policy", "zero", "own", "teacher"]

AUDIT = r"""
static unsigned g_seen;
static double g_loss1[2][6], g_loss3[2][6], g_top1[2][6], g_len, g_evals_sum, g_audited[2], g_nodes_sorted;

static void audit_node(Board *b, const MoveList *list, int ply) {
    ++g_nodes_sorted;
    if (g_seen++ % 8) return;
    char judge_was = g_judge;
    int mode = g_pol_mode, depth = g_pol_depth;
    MoveList by[6];
    for (int k = 0; k < 6; ++k) by[k] = *list;
    order_quiets(b, &by[0], ply);
    g_judge = 0; g_pol_depth = 0; g_pol_weight = 2;
    g_pol_mode = 3; order_quiets_pol68k(b, &by[1], ply, 9, false, false);
    g_pol_mode = 1; order_quiets_pol68k(b, &by[2], ply, 9, false, false);
    g_judge = 'Z'; order_quiets_oracle(b, &by[3], ply);
    g_judge = 'N'; order_quiets_oracle(b, &by[4], ply);
    g_judge = 'T'; g_evals = 0; order_quiets_oracle(b, &by[5], ply);
    g_evals_sum += g_evals;
    /* [0] every move, valued as the oracle sorts it; [1] only safe moves that give no check */
    int best[2] = {-30000, -30000}, plain = 0;
    int value[6][256];
    bool ordinary[6][256];
    for (int k = 5; k >= 0; --k)
        for (int i = 0; i < by[k].count; ++i) {
            HMove m = by[k].move[i];
            Undo undo;
            int v = -30000;
            bool check = false, safe = see_ge(b, m, 0), legal = make_move(b, m, &undo);
            if (legal) {
                check = in_check(b, b->side);
                if (!check) v = -judge(b);
                unmake_move(b, &undo);
                v = check ? (safe ? 1500 : -800) : v - (safe ? 0 : 900);
            }
            value[k][i] = v;
            ordinary[k][i] = legal && safe && !check;
            if (k == 5) {
                if (v > best[0]) best[0] = v;
                if (ordinary[k][i]) { ++plain; if (v > best[1]) best[1] = v; }
            }
        }
    for (int kind = 0; kind < 2; ++kind) {
        if (kind && plain < 2) continue;
        ++g_audited[kind];
        for (int k = 0; k < 6; ++k) {
            int seen = 0, first = -30000, three = -30000;
            for (int i = 0; i < by[k].count && seen < 3; ++i) {
                if (kind && !ordinary[k][i]) continue;
                if (!seen++) first = value[k][i];
                if (value[k][i] > three) three = value[k][i];
            }
            g_loss1[kind][k] += clamp(best[kind] - first, 0, 1000);
            g_loss3[kind][k] += clamp(best[kind] - three, 0, 1000);
            g_top1[kind][k] += first == best[kind];
        }
    }
    g_len += list->count;
    g_judge = judge_was; g_pol_mode = mode; g_pol_depth = depth;
}
"""


def build():
    text = patch((OUT / "player.c").read_text(encoding="utf8"), [
        ("static void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {",
         "static void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes);\n"
         "static bool g_audit;\n" + AUDIT +
         "\nstatic void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {\n"
         "    if (g_audit && !check && depth >= 2 && list->count > 1) {\n"
         "        g_audit = false; audit_node(b, list, ply); g_audit = true;\n    }"),
        ("    Board b;\n    board_set_startpos(&b);", "    open_teacher(argv[4]);\n    g_audit = true;\n    Board b;\n    board_set_startpos(&b);"),
        ('        if (!strncmp(input, "quit", 4)) break;',
         '        if (!strncmp(input, "quit", 4)) break;\n        if (!strncmp(input, "sum", 3)) {\n'
         '            printf("[%f,%f,%f", g_len, g_evals_sum, g_nodes_sorted);\n'
         '            for (int j = 0; j < 2; ++j) {\n'
         '                printf(",%f", g_audited[j]);\n'
         '                for (int k = 0; k < 6; ++k) printf(",%f,%f,%f", g_loss1[j][k], g_loss3[j][k], g_top1[j][k]);\n'
         '            }\n'
         '            printf("]\\n"); fflush(stdout); continue;\n        }'),
    ])
    (OUT / "audit.c").write_text(text, encoding="utf8")
    built = BIG / "build"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-w", "-I", OUT, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "audit.c", "-o", OUT / "audit.o"], check=True)
    teacher = sorted((ROOT / "research/continuations/build").glob("sf_*.o"))
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "audit.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *teacher, "-o", OUT / "audit.exe", "-lpthread"], check=True)


def main():
    build()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    with gzip.open(ROOT / "research/live/matches/screen.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f]
    with gzip.open(BIG / "matches/TB4_RAM1C_65k.jsonl.gz", "rt") as f:
        rows = [json.loads(s) for s in f][1:1+n]
    per_game, moves = [], 0
    p = subprocess.Popen([OUT / "audit.exe", POLICY, "16384", "H", TEACHER], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)

    def ask(text):
        p.stdin.write(text+"\n")
        p.stdin.flush()
        return p.stdout.readline().strip()

    assert p.stdout.readline().strip() == "ready"
    before = np.zeros(41)
    for r in rows:
        ask("new")
        line = []
        for i, t in enumerate(r["games"][0][2]):
            if i % 2:                       # 3.6 played the second side
                ask(fens[r["id"]]+"\t"+" ".join(line))
                moves += 1
            line.append(t[0])
        after = np.array(json.loads(ask("sum")))
        per_game.append(after-before)
        before = after
    p.kill()
    g = np.array(per_game)
    t = g.sum(0)
    seen = t[3]
    print(f"{n} games, {moves} searches, {t[2]/moves:.0f} sorted nodes per search, {seen:.0f} audited, "
          f"{t[0]/seen:.1f} quiets and {t[1]/seen:.1f} teacher evaluations each")
    rng = np.random.default_rng(1)
    boot = g[rng.integers(0, n, (4000, n))].sum(1)
    for j, label in ((0, "every quiet move"), (1, "only safe moves that give no check")):
        base = 3+19*j
        print(f"\n{label}: {100*t[base]/seen:.1f}% of nodes")
        print("            first move gives up (cp)   best of three gives up    first agrees")
        for k, name in enumerate(NAMES):
            a = base+1+3*k
            f = [np.percentile(boot[:, a+i]/boot[:, base], [2.5, 97.5]) for i in range(3)]
            m = t[a:a+3]/t[base]
            print(f"{name:10s} {m[0]:6.1f} [{f[0][0]:5.1f}, {f[0][1]:5.1f}]     {m[1]:6.1f} [{f[1][0]:5.1f}, {f[1][1]:5.1f}]"
                  f"     {100*m[2]:5.1f}% [{100*f[2][0]:4.1f}, {100*f[2][1]:4.1f}]")


if __name__ == "__main__":
    main()
