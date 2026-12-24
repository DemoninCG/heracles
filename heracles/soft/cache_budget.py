"""S4: price only the repeated probe at the quiet_stand → eval_position join."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from disks import PANEL, bench, hash_rows, installed
from player import (HERE, LAB, OUT, PLAYER, TRANSFER, WIDE, build_name, digest,
                    edit, guarded, load, save)

TICK = 123728  # Max Plus: 130240 clocks per tick, --clock-scale 0.95
# Executed path through the linked 68000 evaluator. The two branches are
# taken; the endgame jump and cache-hit return are not executed.
PATH = (("movea.l 4(sp),a0", 16), ("cmpi.b #6,446(a0)", 16), ("bgt.s mg", 10),
        ("moveq #0,d0", 4), ("move.w 442(a0),d0", 12), ("lsl.l #2,d0", 12),
        ("lea g_eval_tt,a1", 12), ("adda.l d0,a1", 8), ("move.w 444(a0),d1", 12),
        ("ori.w #1,d1", 8), ("cmp.w (a1),d1", 8), ("bne.s miss", 10))


def linked(folder):
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    sec, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
            if " .code00002 " in s]
    symbols = {f[2]: int(f[0], 16) for s in sp.check_output(["nm", elf], text=True).splitlines()
               if len(f := s.split()) == 3}
    start = symbols["eval_position"]+int(sec[5], 16)-int(sec[3], 16)
    code = (bytes.fromhex("206f 0004 0c28 0006 01be 6e06 4ef9") +
            symbols["eval_position_eg_c"].to_bytes(4, "big") +
            bytes.fromhex("7000 3028 01ba e588 43f9") + symbols["g_eval_tt"].to_bytes(4, "big") +
            bytes.fromhex("d3c0 3228 01bc 0041 0001 b251 6608 3029 0002 48c0 4e75 48e7 1038"))
    assert elf.read_bytes()[start:start+len(code)] == code
    return code.hex()


def instrument(engine, probe):
    ev, q = engine/"eval.c", engine/"quiet.h"
    edit(ev, "EvalEntry g_eval_tt[EVAL_TT_SIZE];", """EvalEntry g_eval_tt[EVAL_TT_SIZE];
static const Board *pending_board;
static const EvalEntry *pending_slot;
static EvalEntry pending_entry;
static int pending_phase, pending_key;
static unsigned first_probes, first_hits, predictions, repeated;""")
    edit(ev, "        if (ee->key16 == k16) {", """        if (pending_board) {
            if (b != pending_board || pending_phase != b->phase || b->phase <= 6 ||
                pending_key != k16 || pending_slot != ee || ee->key16 == k16 ||
                pending_entry.key16 != ee->key16 || pending_entry.score != ee->score) abort();
            ++repeated;
            pending_board = NULL;
        }
        if (ee->key16 == k16) {""")
    edit(q, "        if (e->key16 == (b->hash_hi | 1u)) return e->score;", """        ++first_probes;
        if (e->key16 == (b->hash_hi | 1u)) { ++first_hits; return e->score; }
        pending_slot = e;
        pending_entry = *e;
        pending_phase = b->phase;
        pending_key = b->hash_hi | 1u;""")
    edit(q, "if (score >= beta + Q_MARGIN) return beta;",
         "if (score >= beta + Q_MARGIN) { ++predictions; return beta; }")
    edit(q, "    }\n    return eval_position(b);", """        pending_board = b;
        Score result = eval_position(b);
        if (pending_board) abort();
        return result;
    }
    return eval_position(b);""")
    edit(probe, "    tt_free();", r"""    fprintf(stderr, "%u %u %u %u\n", first_probes, first_hits, predictions, repeated);
    tt_free();""")


def measure(name):
    jit = load(HERE/"evidence/quiet"/(name+".json"))["jit"]
    folder = OUT/build_name(name, jit["arm"])
    man = bench.manifest(folder)
    assert man["uci"] == jit["uci"] and man["flags"] == jit["flags"]
    # A new measurement can have different HFS dates. Check the complete
    # installed resource fork, not the wall clock of the original build.
    assert digest(folder/"mac.dsk") == man["disk"] and installed(folder)["resource_bytes"] == jit["bytes"]
    assert bench.application(folder) == jit["application"]
    record = dict(application=jit["application"], prefix=linked(folder), suites={})
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        tmp = Path(tmp)
        engine = shutil.copytree(folder/"heracles/engine", tmp/"engine")
        probe = tmp/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        instrument(engine, probe)
        exe = tmp/"events"
        sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *jit["flags"],
                "-I", engine, probe, "-o", exe], check=True)
        record["observer"] = digest(exe)
        for suite, n, lines, _ in bench.guest.check.suites():
            if suite not in PANEL:
                continue
            ref = jit["suites"][suite]
            out = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            assert hash_rows(out.stdout.splitlines()) == ref["trace"]
            probes, hits, skips, repeat = map(int, out.stderr.split())
            assert probes == hits+skips+repeat
            record["suites"][suite] = dict(probes=probes, hits=hits, skips=skips, repeat=repeat, ticks=ref["ticks"])
    total = {k: sum(row[k] for row in record["suites"].values()) for k in ("probes", "repeat", "ticks")}
    saved = total["repeat"] * sum(n for _, n in PATH)
    clocks = total["ticks"] * TICK
    record.update(total=total, ideal_pct=round(100*saved/clocks, 5), advances=500*saved >= clocks)
    print(name, total, record["ideal_pct"], record["advances"], flush=True)
    return record


if __name__ == "__main__":
    guarded()
    path = HERE/"evidence/cache-budget.json"
    if sys.argv[1:] not in ([], ["freeze"]):
        raise SystemExit("usage: cache_budget.py [freeze]")
    results = {n: measure(n) for n in (PLAYER, WIDE, *TRANSFER)}
    save(OUT/path.name, dict(tick=TICK, clocks=dict(PATH), players=results))
    if sys.argv[1:]:
        with path.open("xb") as dest:
            dest.write((OUT/path.name).read_bytes())
    else:
        assert load(path) == load(OUT/path.name)
