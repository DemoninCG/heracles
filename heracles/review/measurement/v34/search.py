"""F3: add four host-only survey policies to M1's verified mirror design."""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

from lab import BOOK, OUT, digest, edit, guarded, make
from common import SW_BITS, tune_defaults
from gates import positions, same, sequence
import factorial

POLICIES = ("policy", "soft", "seehist", "no_null")
FACTORS = [*POLICIES, "CONTH", "SE"]


def extend(src):
    s = src/"engine/search.c"
    with (src/"engine/tune_params.h").open("a") as params:
        params.write("\n"+"".join(f"TP({k}, 0)\n" for k in POLICIES))
        params.write("TP(corr_gain, 16)\n")
    edit(s, "v = (int)raw + (c >> 4);", "v = (int)raw + ((c * tp_corr_gain) >> 8);")
    policies(s)


def policies(s):
    edit(s, "    /* Whole-node pruning", """    if (tp_policy && ply && excl == MV_NONE && g_ctx.eval_stack[ply] != SCORE_NONE &&
        g_ctx.eval_stack[ply-1] != SCORE_NONE) {
        HMove m = g_ctx.move_stack[ply-1];
        if (m && !MV_IS_TACTICAL(m)) {
            int reward = -(int)static_eval - g_ctx.eval_stack[ply-1];
            update_history(&g_ctx.history[b->side^1][MV_FROM64(m)][MV_TO64(m)],
                           clamp16(reward, -64, 64));
        }
    }
    /* Whole-node pruning""")
    edit(s, "if (eval - rfp_margin >= beta) {", """if (eval - rfp_margin >= beta) {
                if (tp_soft) return beta + ((int)eval-beta)/4;""")
    edit(s, "if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {",
         """int threshold = SEE_Q_MARGIN[depth];
                        if (tp_seehist) {
                            int h = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
                            threshold -= h >> 7;
                        }
                        if (!see_ge(b, m, threshold)) {""")
    edit(s, "if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {",
         """if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side) &&
            !(tp_no_null && tte && TT_FLAG(tte) == TT_UPPER && tt_score_to_search(tte->score, ply) < beta+32)) {""")


def settings(design, x):
    switches = dict(zip(FACTORS, x))
    mask = design["parent"] | sum(SW_BITS[k] for k in ("CONTH", "SE") if switches[k] > 0)
    tp = dict(tune_defaults(), corr_gain=16, **{k: int(switches[k] > 0) for k in POLICIES})
    return dict(nodes=design["nodes"], head="K90T8", tp=tp, bits=mask,
                switches=["ALPHARED1", "CORR", "CONTH", "SE"])


def parent():
    from v34.clock import price
    host = json.loads((OUT/"C1/result.json").read_text())
    return 0x24 if host["ci95"][0] > 0 and host["elo"] > 141*math.log2(price("fast")/price("base")) else 4


def setup():
    d = OUT/"switch"
    if not d.exists():
        make("switch", mac=False)
    exe = d/"uci"
    assert json.loads((d/"manifest.json").read_text())["uci"] == digest(exe)
    assert "tt_score_to_search(tte->score, ply) < beta+32" in (d/"heracles/engine/search.c").read_text()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        files, sums = factorial.prepare_heads(exe, Path(tmp))
        pos = positions()
        checks = []
        for mask, ref in ((4, "base"), (0x24, "fast")):
            cmds = ["setoption name SW_ALPHARED1 value 1", f"setoption name HeadFile value {files['K90T8']}",
                    f"setoption name SW_CORR value {int(mask==0x24)}", "ucinewgame"]
            r = same(ref, sequence(exe, cmds, pos), sequence(OUT/ref/"uci", ["ucinewgame"], pos))
            assert r["identical"]
            checks.append(r)
        # A redundant rule can silently fit an effect on pure game noise.
        neutral = ["setoption name SW_ALPHARED1 value 1", "ucinewgame"]
        ref = sequence(exe, neutral, pos[:32])[1]
        for key in FACTORS:
            k = key if key in POLICIES else "SW_"+key
            got = sequence(exe, [f"setoption name {k} value 1", *neutral], pos[:32])[1]
            changes = sum(a != b for a, b in zip(ref, got))
            assert changes > 0, k
            checks.append(dict(factor=k, searches=len(ref), changed=changes))
    (d/"gate.json").write_text(json.dumps(dict(uci=digest(exe), checks=checks, sums=sums), indent=2)+"\n")
    return exe, sums


def run():
    guarded()
    exe, sums = setup()
    d = OUT/"F3"
    d.mkdir(exist_ok=True)
    plan = dict(name="F3", seed=20261221, lines=[13000, 13768], nodes=98304,
                factors=FACTORS, workers=12, parent=parent(), book=digest(BOOK),
                engine=str(exe), engine_sha256=digest(exe), head_checksums=sums)
    path, ledger = d/"design.json", d/"games.jsonl"
    if not path.exists():
        path.write_text(json.dumps(plan, indent=2)+"\n")
    assert json.loads(path.read_text()) == plan
    # Reuse M1's full reset, per-seat settings audit, scheduler and regression.
    os.environ["HERACLES_TMP"] = "/tmp/opencode"
    factorial.KNOWN = FACTORS
    factorial.setting = settings
    factorial.run(path, ledger)
    result = factorial.analyze(path, ledger, d/"result.json")
    assert result["pairs"] == 768


if __name__ == "__main__":
    guarded()
    setup() if sys.argv[1:] == ["gate"] else run()
