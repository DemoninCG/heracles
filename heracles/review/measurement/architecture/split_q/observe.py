"""Price a strict fast-only Q policy on the locked player's public trees."""
from collections import Counter
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
V34 = HERE.parents[1]/"v34"
sys.path[:0] = [str(V34/"final"), str(V34)]
import engine34 as player

LAB = player.LAB
PROBE = LAB/"trials/probe.c"
EVIDENCE = (HERE/"traffic.json", HERE/"offset.json")
FIELDS = ("steps", "reverse", "refresh", "vectors", "reads")
ROWS = ("fast_main", "fast_q", "slow_main", "slow_q", "control_main", "control_q")
EXTRA = ("caught_up", "extra_main", "extra_q", "q2_on_changed_hit", "checksum")
TIMED = ("ordinary", "late", "second")


def compile_observer(tmp, offset):
    import lab
    root = player.extract(tmp)/"engine"
    if offset:
        # Same 65,536 cells and width tags. Separate the two candidate
        # indices of a given position without partitioning the table.
        header = root/"banks.h"
        header.write_bytes((HERE/"banks.h").read_bytes())
        lab.edit(header, "b->hash & 65535u", "(b->hash ^ (in_q ? 32768u : 0u)) & 65535u")
    board, net, search = (root/(k+".c") for k in ("board", "nnue", "search"))
    lab.edit(board, '#include "nnue.h"', '''#include "nnue.h"
static void mark_split(const NnueAcc *);''')
    lab.edit(board, "acc->mv_pc    = pc;", "mark_split(acc);\n        acc->mv_pc    = pc;")
    lab.edit(net, '#include "version.h"', '''#include "version.h"
static void step_count(int, const NnueAcc *, int);
static void refresh_count(int, const Board *);''')
    for side in "wb":
        for ptr, hook in (("acc", "refresh_count(2, b)"), ("cur", "step_count(2, cur, 0)"),
                          ("prev", "step_count(2, k, 1)")):
            clear = f"{ptr}->dirty_{side} = 0;"
            lab.edit(net, clear, clear+" "+hook+";")
    lab.edit(search, "nnue_refresh_slot(b, b->acc);", "nnue_refresh_slot(b, b->acc); split_root(b);")
    stand = "stand_pat = quiet_stand(b, alpha, beta, ply, mode);"
    lab.edit(search, stand, "in_q = 1; "+stand+" in_q = 0;")
    # Cover Q's ply-limit evaluations as well as non-check stand pat.
    text = search.read_text()
    q = text[text.index("Score q_entry(Board *b,"):text.index("/* Staged MovePicker helper")]
    assert q.count("return eval_position(b);") == 2
    lab.edit(search, q, q.replace("return eval_position(b);",
                                 "{ in_q = 1; Score v = eval_position(b); in_q = 0; return v; }"))
    lab.edit(root/"eval.c", "return (Score)ee->score;",
             "request(b, 1, 0, 0); return (Score)ee->score;")
    lab.edit(root/"eval.c", "sc = nnue_eval_board(b);",
             "sc = nnue_eval_board(b); request(b, 0, 0, sc);")
    # Q2 probes before eval_position. On a control hit the tagged cache
    # could miss: check the original eligibility and corrected parent again.
    lab.edit(root/"quiet.h", "if (e->key16 == (b->hash_hi | 1u)) return e->score;", """
        if (e->key16 == (b->hash_hi | 1u)) {
            HMove last = g_ctx.move_stack[ply-1];
            Score v = g_ctx.eval_stack[ply-1];
            int skip = last && !(last & (MF_CAPTURE | MF_PROMO_N | MF_CASTLE_K))
                       && v != SCORE_NONE && -v >= beta + Q_MARGIN;
            request(b, 1, skip, 0);
            return e->score;
        }""")
    code = PROBE.read_text().replace('#include "traffic.h"', '#include "banks.h"')
    code = code.replace("tt_clear();", "tt_clear(); memset(split_keys, 0, sizeof split_keys);")
    exe = tmp/"probe"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-DTRAFFIC_AUDIT", *player.FLAGS,
            "-I", root, "-I", HERE, "-x", "c", "-", "-o", exe], input=code, text=True, check=True)
    return exe


def measure(exe, n, lines, ref):
    proc = sp.run([exe, str(n)], input="\n".join(lines)+"\n", capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.splitlines()
    assert len(out) == ref["searches"] and sum(int(s.split()[-1]) for s in out) == ref["nodes"]
    assert hashlib.sha256("\n".join(out).encode()).hexdigest() == ref["trace"]
    *rows, extra = [list(map(int, s.split())) for s in proc.stderr.splitlines()]
    rec = {k: dict(zip(FIELDS, row, strict=True)) for k, row in zip(ROWS, rows, strict=True)}
    rec.update(zip(EXTRA, extra, strict=True))
    return dict(**rec, searches=len(out), nodes=ref["nodes"], trace=ref["trace"])


def summarize(suites):
    n1 = LAB/"soft/next/evidence"/(player.NAME+".json")
    assert player.digest(n1) == player.load(player.DATA/"engine.json")["qualification"]
    ref = player.load(n1)["jit"]["suites"]
    assert suites.keys() == ref.keys()
    for k, rec in suites.items():
        assert all(rec[key] == ref[k][key] for key in ("searches", "nodes", "trace"))
        assert not any(rec["slow_q"].values())
        assert rec["slow_main"]["reads"] == rec["fast_main"]["reads"]
        assert rec["caught_up"] <= rec["fast_q"]["steps"] + rec["fast_q"]["refresh"]
    data = [suites[name] for name in TIMED]
    totals = {row: sum((Counter(s[row]) for s in data), Counter()) for row in ROWS}
    for row in totals.values():
        row["fills"] = row["steps"] + row["refresh"]
    control = totals["control_main"] + totals["control_q"]
    fast = totals["fast_main"] + totals["fast_q"]
    slow = totals["slow_main"]
    caught = sum(s["caught_up"] for s in data)
    assert fast["fills"] - slow["fills"] == totals["fast_q"]["fills"] - caught
    print("H112 evals: Q / total", totals["control_q"]["reads"], control["reads"])
    print("Q fast fills / later needed slow", totals["fast_q"]["fills"], caught,
          f"({caught / totals['fast_q']['fills']:.3%})")
    print("Extra misses on original hits, main / Q", *(sum(s[k] for s in data) for k in ("extra_main", "extra_q")))
    print("Net additional evaluations", fast["reads"] - control["reads"])
    print(f"Update traffic if only the readout is split: {100*(fast['vectors']/control['vectors']-1):+.3f}%")
    for width in (64, 80):
        print("Fast lanes", width, "(64 observed; 80 projected on the same requests)")
        for k in ("fills", "vectors", "reads"):
            base = 112*control[k]
            split = width*fast[k] + (112-width)*slow[k]
            print(k, f"{100*(split/base-1):+.3f}%")


def observe(offset):
    import lab
    from v34 import bench
    lab.guarded()
    n1 = LAB/"soft/next/evidence"/(player.NAME+".json")
    spec = player.load(player.DATA/"engine.json")
    assert player.digest(n1) == spec["qualification"]
    ref = player.load(n1)["jit"]
    assert spec["host"] == ref["host"] and spec["parent"] == ref["disk"]
    visits = player.load(HERE.parent/"wide_pairs/evidence/W112_s2-loop-predict.json")["suites"]
    suites = {}
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as d:
        exe = compile_observer(Path(d), offset)
        for name, n, lines, _ in bench.guest.check.suites():
            s = measure(exe, n, lines, ref["suites"][name])
            if name in TIMED:
                assert s["control_main"]["reads"] + s["control_q"]["reads"] == visits[name]["evaluations"]
            suites[name] = s
            print(name, s["searches"], "traces matched", flush=True)
    assert sum(v["searches"] for v in suites.values()) == 299
    summarize(suites)
    record = dict(engine=player.digest(player.DATA/"engine.json"), probe=player.digest(PROBE),
                  banks=player.digest(HERE/"banks.h"), fast=64, slow=48, suites=suites)
    if offset:
        record["q_index_xor"] = 32768
    player.freeze(EVIDENCE[offset], record)


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--summary"], ["--offset"]):
        raise SystemExit("usage: python -B observe.py [--summary | --offset]")
    if "--summary" in sys.argv:
        for offset, path in enumerate(EVIDENCE):
            record = player.load(path)
            assert record["banks"] == player.digest(HERE/"banks.h")
            assert record["engine"] == player.digest(player.DATA/"engine.json")
            assert record["probe"] == player.digest(PROBE)
            assert (record["fast"], record["slow"]) == (64, 48)
            assert record.get("q_index_xor", 0) == offset * 32768
            print(path.name)
            summarize(record["suites"])
    else:
        observe("--offset" in sys.argv)
