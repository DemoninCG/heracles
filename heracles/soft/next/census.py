"""N1: bound the eligible work, before choosing an implementation."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from lab_next import (HERE, LAB, OUT, PLAYER, WIDE, TICK, binary, digest, directory,
                      edit, hash_rows, init, panel, save, screen)

PICK = bytes.fromhex("""
    48e7 2030 246f 0010 226f 0014 342f 001a 322f 001e 9441 d241 d2c1 d4c1 5542 6b3c
    3011 2649 41e9 0002 b058 5dca fffc 6c0c 3028 fffe 47e8 fffe 51ca ffee b7c9 671c
    3691 3280 97c9 220b 3412 7000 3032 1000 3480 3582 1000 4cdf 0c04 4e75
    7000 3012 4cdf 0c04 4e75""")


def check_link(folder, name):
    if name == PLAYER:
        pc, pick = binary(folder, "pick_best_move_m68k")
        _, main = binary(folder, "ab_entry")
        site = (bytes.fromhex("2f0b 2f05 2f2e fe48 2f2e fe24 4eb9") +
                pc.to_bytes(4, "big") + bytes.fromhex("3e00 4fef 0010 b06e"))
        assert pick == PICK and main.count(site) == 1
        return dict(pick=pick.hex(), call=site.hex())
    _, read = binary(folder, "nnue_eval_m68k")
    _, update = binary(folder, "nnue_apply_both_m68k")
    _, ev = binary(folder, "eval_position")
    assert bytes.fromhex("4a6b fff2 6616 4a2b 01ca 6610") in ev
    pair = read[32:102]
    assert pair.startswith(bytes.fromhex("2018 6a0c")) and pair*4 in read
    assert bytes.fromhex("7401 720d") + pair*4 + bytes.fromhex("51c9") in read
    block = bytes.fromhex("4cd8 00ff 9099 9299 9499 9699 9899 9a99 9c99 9e99 "
                          "d09a d29a d49a d69a d89a da9a dc9a de9a")
    # The capture arm also starts with the block but subtracts a third
    # stream before storing. Require the immediate MOVEM and its offset.
    for i in range(14):
        store = bytes.fromhex("48eb 00ff")+(32*i).to_bytes(2, "big") if i else bytes.fromhex("48d3 00ff")
        assert update.count(block+store) == 1
    return dict(pair=pair.hex(), block=block.hex(), views=2, trips=14, unroll=4)


def instrument(engine, name):
    if name == PLAYER:
        path = engine/"search.c"
        fields = "generated empty calls single comparisons better last_better swaps tt ep promos ties"
        edit(path, "                cnt = movegen_tactical(b, moves);", """
                cnt = movegen_tactical(b, moves);
                ++events.generated;
                if (!cnt) ++events.empty;""")
        first = "                    HMove cand = pick_best_move(moves, scores, cnt, idx++);"
        edit(path, first, """
                    if (!idx) {
                        int winner = 0;
                        if (cnt <= 0 || cnt > MV_STRIDE) abort();
                        ++events.calls;
                        events.single += cnt == 1;
                        for (int k = 0; k < cnt; ++k) {
                            events.tt += moves[k] == tt_move;
                            events.ep += MV_FLAGS(moves[k]) == MF_EP;
                            events.promos += MV_IS_PROMO(moves[k]);
                            if (!k) continue;
                            ++events.comparisons;
                            events.ties += scores[k] == scores[winner];
                            if (scores[k] > scores[winner]) {
                                winner = k;
                                ++events.better;
                                events.last_better += k+1 == cnt;
                            }
                        }
                        events.swaps += winner != 0;
                    }
""" + first)
    else:
        path = engine/"eval.c"
        fields = "miss late clean slow capture promotion eligible white"
        call = "        sc = nnue_eval_board(b);"
        edit(path, call, """
        NnueAcc *a = b->acc;
        ++events.miss;
        if (b->phase <= 6) ++events.late;
        else if (a && !(a->dirty_w | a->dirty_b)) ++events.clean;
        else if (!a || a->dirty_w != 1 || a->dirty_b != 1 || a <= g_nnue_acc ||
                 a[-1].dirty_w || a[-1].dirty_b || a->rk_pc) ++events.slow;
        else if (a->cap_pc) ++events.capture;
        else if (a->mv_pc != a->mv_to_pc) ++events.promotion;
        else {
            ++events.eligible;
            events.white += b->side == WHITE;
        }
""" + call + """
        if (a && (a->dirty_w || a->dirty_b)) abort();""")
    fields = fields.split()
    path.write_text("static struct { unsigned "+", ".join(fields)+"; } events;\n"+path.read_text())
    return fields


def observe(folder, name, base):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        tmp = Path(tmp)
        fields = instrument(shutil.copytree(folder/"heracles/engine", tmp/"engine"), name)
        probe = tmp/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        fmt = " ".join(["%u"]*len(fields))
        args = ", ".join("events."+k for k in fields)
        edit(probe, "    tt_free();", f'    fprintf(stderr, "{fmt}\\n", {args});\n    tt_free();')
        exe = tmp/"observe"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *base["build"]["flags"],
                "-I", tmp/"engine", probe, "-o", exe], check=True)
        stats = {}
        for key, n, lines in panel():
            run = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            assert hash_rows(run.stdout.splitlines()) == base["suites"][key]["trace"]
            stats[key] = dict(zip(fields, map(int, run.stderr.split()), strict=True))
        return digest(exe), stats


def price(name, records, ticks):
    c = sum((Counter(v) for v in records.values()), Counter())
    if name == PLAYER:
        assert c["calls"]+c["empty"] == c["generated"]
        many = c["calls"]-c["single"]
        # Strict improvement: DBLT falls through without decrementing.
        # Otherwise it either loops or exhausts. BGE consumes the old flags.
        hits = c["better"]
        last = c["last_better"]
        miss_last = many-last
        other = c["comparisons"]-hits-miss_last
        assert min(hits-last, miss_last, other) >= 0
        parts = dict(
            args_jsr_pop=c["calls"]*(12+12+24+24+20+8),
            enter=c["calls"]*(32+16+16+12+12+4+4+8+8+4),
            init=c["single"]*10 + many*(8+8+4+8),
            compare=c["comparisons"]*8,
            no_change=10*other+(14+10)*miss_last,
            improve=hits*(12+8+12+8+10)+4*last,
            leave=c["calls"]*(36+16))
        # Stop at .pbm_done: testing for/performing the swap, returning
        # the move and advancing the outer picker are still owed.
    else:
        assert sum(c[k] for k in ("late", "clean", "slow", "capture", "promotion", "eligible")) == c["miss"]
        parts = dict(reload=12*112*c["eligible"])
    saved = sum(parts.values())
    return dict(counts=c, parts=parts, ideal_pct=round(100*saved/(ticks*TICK), 6),
                advances=500*saved >= ticks*TICK)


if __name__ == "__main__":
    init()
    results = {}
    for name in (PLAYER, WIDE):
        base = screen(name, "control")
        folder = directory(name, "control")
        code = check_link(folder, name)
        observer, events = observe(folder, name, base)
        budget = price(name, events, base["ticks"])
        print(name, budget, flush=True)
        results[name] = dict(base=base, code=code, observer=observer, events=events, budget=budget)
    save(OUT/"census.json", results)
