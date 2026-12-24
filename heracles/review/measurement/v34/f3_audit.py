"""Postmortem only: shadow the four rejected F3 rules on archived 3.3 trees."""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from lab import BOOK, HERE, LAB, REV, book, digest, edit, guarded, source
from v34.warm import N, replay

FIELDS = """
policy negative minus64 plus64 eligible_cutoffs negative_cutoffs
depth2_cutoffs depth2_minus64
rfp_move_returns soft_changes_alpha_test soft_ignored_by_best
quiet_see changed_margin newly_rejected newly_accepted depth2_rejected
null_completed veto veto_cutoff veto_threat
""".split()


def observer(tmp):
    engine = source(tmp)/"engine"
    s, probe = engine/"search.c", engine/"observer.c"
    shutil.copy(LAB/"trials/probe.c", probe)
    edit(s, "AB_LINK SearchCtx g_ctx;", f"""AB_LINK SearchCtx g_ctx;
enum {{ {', '.join(FIELDS)}, field_count }};
static unsigned hits[field_count];
static int reward[MAX_PLY], soft_delta[MAX_PLY];""")
    # A re-search replaces the previous child result. TT hits, checks and
    # direct Q calls must not inherit an earlier visit's proposed update.
    edit(s, "    if (!d && !check) return", """    reward[ply] = SCORE_NONE;
    soft_delta[ply] = 0;
    if (!d && !check) return""")
    edit(s, "    /* Whole-node pruning", """    if (ply && g_ctx.eval_stack[ply] != SCORE_NONE &&
        g_ctx.eval_stack[ply-1] != SCORE_NONE && g_ctx.move_stack[ply-1] &&
        !MV_IS_TACTICAL(g_ctx.move_stack[ply-1])) {
        int r = -(int)static_eval - g_ctx.eval_stack[ply-1];
        reward[ply] = r;
        ++hits[policy];
        hits[negative] += r < 0;
        hits[minus64] += r <= -64;
        hits[plus64] += r >= 64;
    }
    /* Whole-node pruning""")
    edit(s, "                return eval;", """                int excess = (int)eval - beta;
                soft_delta[ply] = excess - excess/4;
                return eval;""")
    edit(s, "                if (sc > best_score) {", """                int r = reward[ply+1];
                if (r != SCORE_NONE && sc >= beta) {
                    if (is_tact) abort();
                    ++hits[eligible_cutoffs];
                    hits[negative_cutoffs] += r < 0;
                    hits[depth2_cutoffs] += depth == 2;
                    hits[depth2_minus64] += depth == 2 && r <= -64;
                }
                if (soft_delta[ply+1]) {
                    int softer = sc + soft_delta[ply+1]; /* child score was negated */
                    ++hits[rfp_move_returns];
                    hits[soft_changes_alpha_test] += (softer > alpha) != (sc > alpha);
                    hits[soft_ignored_by_best] += softer <= best_score;
                }
                if (sc > best_score) {""")
    edit(s, "if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {", """int h = have_hist ? m_hist :
                            g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
                        int margin = SEE_Q_MARGIN[depth];
                        int pass = see_ge(b, m, margin);
                        int alt = see_ge(b, m, margin - (h >> 7));
                        ++hits[quiet_see];
                        hits[changed_margin] += (h >> 7) != 0;
                        hits[newly_rejected] += pass && !alt;
                        hits[newly_accepted] += !pass && alt;
                        hits[depth2_rejected] += depth == 2 && pass && !alt;
                        if (!pass) {""")
    # The null search can overwrite the TT entry. Read the bound before it.
    edit(s, "            g_ctx.move_stack[ply] = MV_NONE;", """            int block = tte &&
                TT_FLAG(tte) == TT_UPPER && tt_score_to_search(tte->score, ply) < beta+32;
            g_ctx.move_stack[ply] = MV_NONE;""")
    edit(s, "            if (nsc >= beta) {", """            ++hits[null_completed];
            if (block) {
                ++hits[veto];
                hits[veto_cutoff] += nsc >= beta;
                hits[veto_threat] += nsc < beta && g_ctx.child_best[ply+1] != MV_NONE;
            }
            if (nsc >= beta) {""")
    edit(probe, "search_go(&b, &lim, &res);", r"""memset(hits, 0, sizeof hits);
        search_go(&b, &lim, &res);
        for (int i=0; i<field_count; ++i)
            fprintf(stderr, "%u%c", hits[i], i+1 == field_count ? '\n' : ' ');""")
    exe = tmp/"observer"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-DHERACLES_V33",
            probe, "-o", exe], check=True)
    return exe


def audit():
    guarded()
    evidence = HERE/"evidence"
    gate = json.loads((evidence/"gate.json").read_text())
    assert REV == gate["revision"] and digest(BOOK) == gate["book"]
    path = evidence/"warm.json.gz"
    assert digest(path) == json.loads((evidence/"warm.json").read_text())["sha256"]
    games = json.loads(gzip.decompress(path.read_bytes()))
    assert [r["line"] for r in games] == list(range(18000, 18064))
    groups = {"cold": Counter(), "warm": Counter()}
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = observer(Path(tmp))
        for game, fen in zip(games, book(18000, 18064), strict=True):
            for side, player in enumerate(game["players"]):
                commands = ["!"+fen]
                for j, move in enumerate(game["moves"]):
                    if j % 2 == side:
                        commands.append("?")
                    commands.append("+"+move)
                rows = replay(exe, commands, player["base"])
                assert len(rows) == 6
                for i, row in enumerate(rows):
                    counts = dict(zip(FIELDS, row, strict=True))
                    groups["warm" if i else "cold"].update(counts, searches=1)
    assert groups["cold"]["searches"] == 128 and groups["warm"]["searches"] == 640
    return dict(revision=REV, warm_source=digest(path), counts_per_turn=N, **groups)


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
