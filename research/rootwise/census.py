"""Where does 3.6 spend its counts, and how large are the families it visits?

Builds a counting copy of the search (decisions unchanged, checked) and runs
the live pilot positions at a tournament-like budget.

    python -B research/rootwise/census.py
"""

import gzip
import json
import os
import subprocess

from make import ENGINE, OUT, ROOT, SIMPLE, replace

EXE = OUT / "census.exe"

COUNTERS = r"""
#include <stdio.h>
static unsigned long long node_n[3][32], made_n[3][32], width_n[3][5][12], q_n, q_eval, q_cut, q_made, q_gen,
                          q_width[12], main_eval, early[4], calls;
static int slot(int d) { return d < 0 ? 0 : d > 31 ? 31 : d; }
static int step(int n) { return n > 11 ? 11 : n; }
static void census_print(void) {
    printf("{\"calls\":%llu,\"early\":[%llu,%llu,%llu,%llu],\"q\":[%llu,%llu,%llu,%llu,%llu]", calls,
           early[0], early[1], early[2], early[3], q_n, q_eval, q_cut, q_gen, q_made);
    printf(",\"qwidth\":[");
    for (int i = 0; i < 12; ++i) printf("%s%llu", i ? "," : "", q_width[i]);
    printf("],\"nodes\":[");
    for (int t = 0; t < 3; ++t) for (int d = 0; d < 32; ++d)
        printf("%s[%llu,%llu]", t+d ? "," : "", node_n[t][d], made_n[t][d]);
    printf("],\"width\":[");
    for (int t = 0; t < 3; ++t) for (int d = 0; d < 5; ++d) for (int i = 0; i < 12; ++i)
        printf("%s%llu", t+d+i ? "," : "", width_n[t][d][i]);
    printf("]}\n");
}
"""


def build():
    code = (SIMPLE / "search.c").read_text(encoding="utf8")
    code = replace(code, '#include "policy.h"\n', '#include "policy.h"\n' + COUNTERS)
    code = replace(code, "    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);\n",
                   "    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);\n    ++calls;\n")
    code = replace(code, "proves_bound(entry, stored, alpha, beta)) return stored;",
                   "proves_bound(entry, stored, alpha, beta)) { ++early[0]; return stored; }")
    code = replace(code, "            return estimate;", "            { ++early[1]; return estimate; }")
    code = replace(code, "if (turn.stopped || score <= alpha) return score;",
                   "if (turn.stopped || score <= alpha) { ++early[2]; return score; }")
    code = replace(code, "if (score >= beta) return score >= SCORE_MATE_IN_MAX ? beta : score;",
                   "if (score >= beta) { ++early[3]; return score >= SCORE_MATE_IN_MAX ? beta : score; }")
    code = replace(code, "    if (excluded) return n.best;\n",
                   "    { int t = n.best >= beta ? 0 : n.best > original ? 1 : 2, d = slot(depth);\n"
                   "      ++node_n[t][d]; made_n[t][d] += n.legal; if (d < 5) ++width_n[t][d][step(n.legal)]; }\n"
                   "    if (excluded) return n.best;\n")
    code = replace(code, "        stand = best = stand_pat(b, alpha, beta, ply, frontier);\n",
                   "        stand = best = stand_pat(b, alpha, beta, ply, frontier);\n        ++q_eval; q_cut += best >= beta;\n")
    code = replace(code, "        if (!list.count) return best;\n",
                   "        if (!list.count) { ++q_width[0]; return best; }\n        ++q_gen;\n")
    code = replace(code, "    int original = alpha, stand = -SCORE_INF, best = -SCORE_INF;\n",
                   "    ++q_n;\n    int made = 0;\n    int original = alpha, stand = -SCORE_INF, best = -SCORE_INF;\n")
    code = replace(code, "        int score = tactical_reply(b, move, alpha, beta, ply, stand);\n        if (turn.stopped) return 0;\n",
                   "        int score = tactical_reply(b, move, alpha, beta, ply, stand);\n        if (turn.stopped) return 0;\n"
                   "        made += score != -SCORE_INF;\n")
    code = replace(code, "    if (check && !winner) return -SCORE_MATE + ply;\n",
                   "    if (!check) { ++q_width[step(made)]; q_made += made; }\n"
                   "    if (check && !winner) return -SCORE_MATE + ply;\n")
    (OUT / "census_search.c").write_text(code + "\nvoid census(void) { census_print(); }\n", encoding="utf8")
    uci = (SIMPLE / "uci.c").read_text(encoding="utf8")
    uci = replace(uci, '        else if (!strcmp(line, "quit")) break;',
                  '        else if (!strcmp(line, "census")) { extern void census(void); census(); }\n'
                  '        else if (!strcmp(line, "quit")) break;')
    (OUT / "census_uci.c").write_text(uci, encoding="utf8")
    subprocess.run([os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-I", SIMPLE, "-I", ENGINE,
                    "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31", OUT/"census_uci.c", OUT/"census_search.c",
                    SIMPLE/"history.c", SIMPLE/"evaluation.c", ENGINE/"board.c", ENGINE/"movegen.c", ENGINE/"tt.c",
                    "-o", EXE], check=True)


def main():
    if not EXE.exists():
        build()
    with gzip.open(ROOT/"research/live/pilot.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f][:40]
    text = "".join(f"ucinewgame\nposition fen {x}\ngo nodes 163840\n" for x in fens)
    out = subprocess.run([EXE], input=text+"census\nquit\n", text=True, capture_output=True, check=True).stdout
    base = subprocess.run([SIMPLE/"build/simple.exe"], input=text+"quit\n", text=True, capture_output=True, check=True).stdout
    lines = out.splitlines()
    data = json.loads(next(s for s in lines if s[0] == "{"))
    assert [s for s in lines if s[0] != "{"] == base.splitlines(), "counting must not change play"
    q, qeval, qcut, qgen, qmade = data["q"]
    total = data["calls"]+q
    print(f"{len(fens)} searches, {total/len(fens):,.0f} positions entered each (handoffs counted once)")
    print(f"quiescence {100*q/total:.0f}% of positions; of its stand pats {100*qcut/qeval:.0f}% cut at once, "
          f"{100*(qeval-qcut-qgen)/qeval:.0f}% have no capture worth trying")
    w = data["qwidth"]
    print("captures searched when not cut:", " ".join(f"{i}:{100*x/sum(w):.0f}%" for i, x in enumerate(w[:6])))
    e = data["early"]
    print(f"main positions leaving before any move: table {100*e[0]/data['calls']:.0f}%, static {100*e[1]/data['calls']:.0f}%, "
          f"razor {100*e[2]/data['calls']:.0f}%, null move {100*e[3]/data['calls']:.0f}%")
    nodes = [data["nodes"][32*t:32*t+32] for t in range(3)]
    made = sum(x[1] for t in nodes for x in t)
    print("depth   fail high: nodes, moves each    fail low: nodes, moves each    share of all main moves made")
    for d in range(1, 9):
        hi, lo = nodes[0][d], nodes[2][d]
        m = sum(nodes[t][d][1] for t in range(3))
        print(f"{d:4d} {hi[0]/len(fens):15,.0f} {hi[1]/max(hi[0], 1):8.2f} {lo[0]/len(fens):18,.0f} {lo[1]/max(lo[0], 1):8.2f} {100*m/made:20.0f}%")
    w = [data["width"][12*(5*t+d):12*(5*t+d)+12] for t in (2,) for d in (1, 2, 3)]
    for d, x in zip((1, 2, 3), w):
        print(f"moves searched at fail-low nodes, depth {d}:", " ".join(f"{i}{'+' if i == 11 else ''}:{100*v/max(sum(x), 1):.0f}%" for i, v in enumerate(x) if i))


if __name__ == "__main__":
    main()
