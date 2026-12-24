"""Audit H112 invariant-load and fixed-trip costs on all timed searches.

Instrument the host's *inputs* to lazy sync, not its machine-specific
implementation. Reconstruct the Mac dispatch, leaving the C path intact.
"""
from collections import Counter
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from workshop import LAB, OUT, WIDE, base, checks, digest, edit, folder, init, lab, save, sweep

FIELDS = ("roots miss mid late clean fused apply slow chain chain_calls "
          "bucket_change off_root ab_probe").split()

OBSERVE = """
        ++stage.miss;
        int phase = b->phase < 0 ? 0 : (b->phase > 24 ? 24 : b->phase);
        int bucket = NNUE_PHASE_BKT[phase];
        stage.off_root += stage_root != bucket;
        stage.bucket_change += stage_prev != bucket;
        stage_prev = bucket;
        NnueAcc *a = b->acc;
        if (phase > 6) ++stage.mid; else ++stage.late;
        if (!a) ++stage.slow;
        else if (!(a->dirty_w | a->dirty_b)) ++stage.clean;
        else if (a > g_nnue_acc && a->dirty_w == 1 && a->dirty_b == 1 &&
                 !a[-1].dirty_w && !a[-1].dirty_b && !a->rk_pc) {
            if (phase > 6 && !a->cap_pc && a->mv_pc == a->mv_to_pc) ++stage.fused;
            else ++stage.apply;
        } else {
            ++stage.slow;
            NnueAcc *p = a;
            while (p > g_nnue_acc && p->dirty_w == 1 && p->dirty_b == 1 && !p->rk_pc) --p;
            if (!(p->dirty_w | p->dirty_b)) {
                ++stage.chain;
                stage.chain_calls += a-p;
            }
        }
        sc = nnue_eval_board(b);
        if (a && (a->dirty_w || a->dirty_b)) abort();"""


def observe(source, ref):
    data = {}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        engine = shutil.copytree(source/"engine", root/"engine")
        path = engine/"eval.c"
        path.write_text("static struct { unsigned "+", ".join(FIELDS)+"; } stage;\n"
                        "static void stage_ab(void) { ++stage.ab_probe; }\n"
                        "static int stage_root, stage_prev;\n"+path.read_text())
        edit(path, "        sc = nnue_eval_board(b);", OBSERVE)
        edit(engine/"search.c", "    tte = tt_probe(b->hash, b->hash_hi);\n    if (tte) {\n#ifdef HERACLES_SB",
             "    stage_ab();\n    tte = tt_probe(b->hash, b->hash_hi);\n    if (tte) {\n#ifdef HERACLES_SB")
        probe = root/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        edit(probe, "        search_go(&b, &lim, &res);", """
        ++stage.roots;
        stage_root = NNUE_PHASE_BKT[b.phase < 0 ? 0 : (b.phase > 24 ? 24 : b.phase)];
        stage_prev = -1;
        search_go(&b, &lim, &res);""")
        fmt = " ".join(["%u"]*len(FIELDS))
        args = ", ".join("stage."+k for k in FIELDS)
        edit(probe, "    tt_free();", f'    fprintf(stderr, "{fmt}\\n", {args});\n    tt_free();')
        exe = root/"observe"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *ref["jit"]["flags"],
                "-I", engine, probe, "-o", exe], check=True)
        for key, n, lines, _ in lab.bench.guest.check.suites():
            if key not in lab.PANEL:
                continue
            run = sp.run([exe, str(n)], input="\n".join(lines)+"\n", capture_output=True, text=True, check=True)
            rows = run.stdout.splitlines()
            assert lab.hash_rows(rows) == ref["jit"]["suites"][key]["trace"]
            data[key] = dict(zip(FIELDS, map(int, run.stderr.split()), strict=True))
            assert data[key]["roots"] == len(rows)
        return data, digest(exe)


def links(path):
    code, _ = sweep.dump(path)
    names = ("nnue_eval_m68k", "nnue_apply_both_m68k", "ab_entry", "n1_sync", "eval_position")
    text = {name: [t for pc, sym, t in code if sym == name] for name in names}
    assert sum(t.startswith("dbf ") for t in text[names[0]]) == 2
    assert not any(t.startswith("db") for t in text[names[1]])
    assert sum(t.startswith("dbf ") for t in text["n1_sync"]) == 1
    selected = {s: [t for t in seq if t.startswith("dbf ") or any("<"+k+">" in t for k in
                ("g_tt", "g_mask", "edge_direct", "NNUE_PHASE_BKT", "g_nnue_lut_bkt", "g_nnue_b1"))]
                for s, seq in text.items()}
    ab = text["ab_entry"]
    at, = [i for i, t in enumerate(ab) if "<g_mask>" in t]
    selected["ab_cut"] = ab[at-5:at+4]
    assert any("<g_tt>" in t for t in selected["ab_cut"]) and ab[at+1].startswith("lsll #4,")
    return dict(instructions=selected, signatures={s: checks.normalized(path, s)["code"] for s in names})


def price(data, ticks):
    c = sum(map(Counter, data.values()), Counter())
    n = c["miss"]
    assert c["mid"]+c["late"] == n == sum(c[k] for k in ("clean", "fused", "apply", "slow"))
    plain, fused, both = n-c["fused"], c["fused"], c["apply"]+c["chain_calls"]
    total = ticks*lab.TICK
    # Deliberately optimistic. For AB even allow deleting the whole
    # mask and TT base load, null compare and branch. Don't count a
    # shift of a per-position value as a root-invariant computation.
    root = dict(ab=c["ab_probe"]*(22+20+10+12), edge=(both+fused)*12)
    # LUT base and sign-extended bias from caller stack. Include the
    # analogous two table-indexed loads and sign extension in n1_sync.
    # Replacing by immediates would *still* cost 12 per long.
    operand = dict(plain=plain*32, fused=fused*(18+14+4+4))
    # Changing two immediate longs: at least 4 data writes (16 clocks)
    # per activation. Ignore code fetch, dispatch, guards, restoration.
    optimistic = sum(root.values())+sum(operand.values())-16*(c["roots"]+c["bucket_change"])
    # Static unrolling also removes the exact loop seeds and DBRAs.
    # Keep the view swaps. N1 calls its two views explicitly.
    loops = dict(plain=plain*(4+2*(4+13*10+14)+10+14), fused=fused*2*(4+6*10+14), apply=0)
    # A changed consumer can also avoid bucket selection in the producer
    # (very loose, including the producer LEAs), but it must *know* when
    # the bucket changed. Do not double count N1 loads included above.
    broader = optimistic+c["mid"]*(4+12+8+10+12+14+4+12+4+12)+(c["mid"]-fused)*(14+4+12+26)
    pct = lambda x: round(x*100/total, 6)
    return dict(counts=c, raw_clocks=total, root=root, operand=operand, loops=loops,
                root_pct=pct(sum(root.values())), operand_pct=pct(optimistic), loop_pct=pct(sum(loops.values())),
                expanded_pct=pct(broader), static_and_operand_pct=pct(sum(loops.values())+optimistic))


if __name__ == "__main__":
    init()
    ref, _ = base(WIDE)
    path = folder(WIDE, "base")
    assert digest(path/"tournament.dsk") == ref["jit"]["disk"]
    linked = links(path)
    print(linked["instructions"], flush=True)
    counts, exe = observe(path/"heracles", ref)
    result = price(counts, ref["total"]["ticks"])
    print(result, flush=True)
    save(OUT/"stage.json", dict(linked=linked, data=counts, host=exe, price=result))
