"""Two follow-ups added after plan.md, so read them as exploratory.

    python -B research/referee/value.py teacher-value ORF:T:2 --cap 16384
    python -B research/referee/value.py soft16 POLB:2:2 --cap 16384 --model research/referee/build/soft16.pol68k

`ORF` is the `ORD` oracle whose value for each move also decides that move's
futility, in place of the node's one static score. Same nodes, same calls.
`--model` plays any .pol68k file. Results join the others in matches/.
"""

import argparse
import gzip
import json
import subprocess
import time

import make
import match
from make import BIG, ENGINE, HERE, OUT, ROOT, SIMPLE, patch

EXE = OUT / "value.exe"


def build():
    search = patch((BIG / "build/pol68k_search.inc").read_text(encoding="utf8"), [
        ("    if (futile(n->eval, child, n->alpha)) {\n        int bound = child ? n->eval : n->alpha;\n"
         "        if (bound > n->best) n->best = bound;\n",
         "    bool own = g_use_value && g_cur_has_pol[n->ply] && g_cur_pol_rank[n->ply] >= 0;\n"
         "    int estimate = own ? g_value[n->ply][g_cur_pol_rank[n->ply]] : n->eval;\n"
         "    if (futile(estimate, child, n->alpha)) {\n        int bound = child ? estimate : n->alpha;\n"
         "        if (bound > n->best) n->best = bound;\n        if (own) return true;   /* a verdict on this move alone */\n"),
    ])
    (OUT / "value_search.inc").write_text(search, encoding="utf8")
    text = patch((OUT / "player.c").read_text(encoding="utf8"), [
        ("static char g_judge;", "static bool g_use_value;\nstatic int g_value[MAX_PLY + 8][256];\nstatic char g_judge;"),
        ("    for (int i = 0; i < list->count; ++i) list->score[i] = hist[i];\n}",
         "    for (int i = 0; i < list->count; ++i) list->score[i] = hist[i];\n"
         "    if (g_use_value) {\n        memcpy(g_value[ply], value, sizeof(int)*list->count);\n"
         "        g_cur_has_pol[ply] = true;\n    }\n}"),
        ('    if (strncmp(mbuf, "ORD:", 4) == 0) {\n',
         '    if (strncmp(mbuf, "ORD:", 4) == 0 || strncmp(mbuf, "ORF:", 4) == 0) {\n        g_use_value = mbuf[2] == \'F\';\n'),
        ('#include "pol68k_search.inc"', '#include "value_search.inc"'),
    ])
    (OUT / "value.c").write_text(text, encoding="utf8")
    built = BIG / "build"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-I", OUT, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "value.c", "-o", OUT / "value.o"], check=True)
    teacher = sorted((ROOT / "research/continuations/build").glob("sf_*.o"))
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "value.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *teacher, "-o", EXE, "-lpthread"], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name")
    p.add_argument("policy")
    p.add_argument("--cap", type=int, default=16384)
    p.add_argument("--other", type=int)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("--model")
    p.add_argument("-j", type=int, default=7)
    a = p.parse_args()
    out = match.DATA / f"{a.name}.jsonl.gz"
    if out.exists():
        p.error("already played")
    if not EXE.exists():
        build()

    def engine(policy, cap):
        model = match.TEACHER if policy.startswith("OR") and policy[4] == "T" else (
            a.model or match.POLICY) if policy.startswith("POL") else "none"
        q = subprocess.Popen([EXE, model, str(cap), policy], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             text=True, bufsize=1, creationflags=0x4000)
        assert q.stdout.readline().strip() == "ready"
        return q
    match.engine = engine
    begin = time.monotonic()
    rows = match.run(a.policy, a.cap, a.other or a.cap, match.read(HERE / "starts.jsonl.gz")[:a.n], a.j)
    header = dict(policy=a.policy, cap=a.cap, other=a.other or a.cap, model=a.model, seconds=round(time.monotonic()-begin))
    with gzip.open(out, "wt") as f:
        for r in [header, *rows]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    match.describe(out, match.clusters())


if __name__ == "__main__":
    main()
