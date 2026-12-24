"""I1a: check how main-search correction changes Q2 on the frozen player's trees."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from lab import LAB, OUT, book, digest, edit, guarded
from v34.bench import manifest, trace
from v34.warm import N, replay

GROUPS = ("neither", "raw_only", "corrected_only", "both")


def observer(tmp, folder, flags):
    src = tmp/"engine"
    shutil.copytree(folder/"heracles/engine", src)
    h, s, probe = src/"quiet.h", src/"search.c", src/"observer.c"
    shutil.copy(LAB/"trials/probe.c", probe)
    edit(h, "static inline Score quiet_stand", """static Score before_correction[MAX_PLY];
static unsigned hits[4][3];
static inline Score quiet_stand""")
    edit(s, "g_ctx.eval_stack[ply] = static_eval;", """before_correction[ply] = raw_eval;
            g_ctx.eval_stack[ply] = static_eval;""")
    edit(h, "if (score >= beta + Q_MARGIN) return beta;", """const NnueAcc *a = b->acc;
            if (!a || a->mv_from != MV_FROM88(m) || a->mv_to != MV_TO88(m) ||
                a->cap_pc || a->rk_pc || a->mv_pc != a->mv_to_pc) abort();
            int raw = -before_correction[ply-1] >= beta + Q_MARGIN;
            int skip = score >= beta + Q_MARGIN;
            unsigned *row = hits[raw + 2*skip];
            EvalEntry saved = *e;
            Score actual = eval_position(b);
            if (e->key16 != (b->hash_hi | 1u) || actual != e->score) abort();
            row[0]++;
            row[1] += actual < beta;
            row[2] += actual <= beta-100;
            if (!skip) return actual;
            g_eval_tt[b->hash & EVAL_TT_MASK] = saved;
            return beta;""")
    edit(probe, "search_go(&b, &lim, &res);", r"""memset(hits, 0, sizeof hits);
        search_go(&b, &lim, &res);
        for (int k = 0; k < 4; ++k)
            fprintf(stderr, "%u %u %u%c", hits[k][0], hits[k][1], hits[k][2], k == 3 ? '\n' : ' ');""")
    exe = tmp/"observer"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-DC3_CHECK", *flags,
            probe, "-o", exe], check=True)
    return exe


def audit():
    guarded()
    source = OUT/"warm.json.gz"
    folder = OUT/"integrated"
    data = manifest(folder)
    assert data["flags"] == ["-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32"]
    games = json.loads(gzip.decompress(source.read_bytes()))
    assert [g["line"] for g in games] == list(range(18000, 18064))
    totals = {t: {g: Counter() for g in GROUPS} for t in ("cold", "warm")}
    sha = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = observer(Path(tmp), folder, data["flags"])
        for game, fen in zip(games, book(18000, 18064), strict=True):
            for side in (0, 1):
                commands = ["!"+fen]
                for j, m in enumerate(game["moves"]):
                    if j % 2 == side:
                        commands.append("?")
                    commands.append("+"+m)
                expected = trace(folder/"probe", N, commands)
                rows = replay(exe, commands, expected)
                assert len(rows) == 6
                sha.update(("\n".join(expected)+"\n").encode())
                for i, row in enumerate(rows):
                    assert len(row) == 12
                    for k, group in enumerate(GROUPS):
                        n, low, severe = row[3*k:3*k+3]
                        assert n >= low >= severe >= 0
                        totals["warm" if i else "cold"][group].update(
                            searches=1, visits=n, below_beta=low, short_by_100=severe)
    record = dict(warm_source=digest(source), trace=sha.hexdigest(), player=data["uci"],
                  probe=digest(folder/"probe"), **totals)
    (OUT/"parent_audit.json").write_text(json.dumps(record, indent=2)+"\n")
    print(record)


if __name__ == "__main__":
    audit()
