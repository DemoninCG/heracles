"""Profile contracts, not sampled PCs. Retain the linked call neighborhoods too."""
from collections import Counter
import shutil
import subprocess as sp
import tempfile
from pathlib import Path

from workshop import LAB, OUT, PLAYER, base, baseline, checks, digest, edit, init, lab, save, sweep

FIELDS = ("pick single unchanged swap comparisons updates see castle free scan probes "
          "miss hit0 hit1 tag0 tag1 writes quiet batches").split()


def instrument(engine):
    search = engine/"search.c"
    board = engine/"board.c"
    tt = engine/"tt.c"
    board.write_text("static struct { unsigned "+", ".join(FIELDS)+"; } p2;\n"+board.read_text())
    edit(board, "    if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) return (0 >= threshold);", """
    ++p2.see;
    if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
        ++p2.castle;
        return (0 >= threshold);
    }""")
    edit(board, "    if (swap <= 0) return 1; /* Even if attacker is captured for free, still >= threshold! */",
         "    if (swap <= 0) { ++p2.free; return 1; }\n    ++p2.scan;")
    edit(search, "    int best_i = start;", """
    ++p2.pick;
    p2.single += n-start == 1;
    p2.comparisons += n-start-1;
    int best_i = start;""")
    edit(search, "            best_i = i;", "            ++p2.updates; best_i = i;")
    edit(search, "    if (best_i != start) {", """
    p2.unchanged += best_i == start && n-start > 1;
    p2.swap += best_i != start;
    if (best_i != start) {""")
    edit(search, "                            uint32_t part = order_quiets(",
         "                            ++p2.batches; p2.quiet += cnt - q_spec_end;\n"
         "                            uint32_t part = order_quiets(")
    edit(tt, "    if (!g_tt) return NULL;", "    ++p2.probes; if (!g_tt) return NULL;")
    edit(tt, "    if (!g_tt) return;", "    ++p2.writes; if (!g_tt) return;")
    for i in range(2):
        text = f"if (b->e[{i}].key16 == hash_hi && TT_FLAG(&b->e[{i}]) != TT_NONE) return &b->e[{i}];"
        edit(tt, text, f"""if (b->e[{i}].key16 == hash_hi) {{
        ++p2.tag{i};
        if (TT_FLAG(&b->e[{i}]) != TT_NONE) {{ ++p2.hit{i}; return &b->e[{i}]; }}
    }}""")
    edit(tt, "    return NULL;\n}", "    ++p2.miss; return NULL;\n}")


def observe(src, panel):
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        root = Path(d)
        instrument(shutil.copytree(src/"engine", root/"engine"))
        probe = root/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        fmt = " ".join(["%u"]*len(FIELDS))
        args = ", ".join("p2."+k for k in FIELDS)
        edit(probe, "    tt_free();", f'    fprintf(stderr, "{fmt}\\n", {args});\n    tt_free();')
        exe = root/"measure"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *panel["build"]["flags"],
                "-I", root/"engine", probe, "-o", exe], check=True)
        stats = {}
        for key, n, lines in lab.panel():
            r = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            assert lab.hash_rows(r.stdout.splitlines()) == panel["suites"][key]["trace"]
            stats[key] = dict(zip(FIELDS, map(int, r.stderr.split()), strict=True))
        return digest(exe), stats


def price(stats, ticks):
    c = sum(map(Counter, stats.values()), Counter())
    assert c["see"] == c["castle"]+c["free"]+c["scan"]
    assert c["pick"] == c["single"]+c["unchanged"]+c["swap"]
    assert c["probes"] == c["miss"]+c["hit0"]+c["hit1"]
    # Optimistic component deletions. Not mutually additive or inclusive of caller effects.
    parts = dict(see_early_frame=c["free"]*(96+100), pick_frame=c["pick"]*(32+36),
                 pick_two_long_inputs=c["pick"]*(2*16+2*12),
                 tt_mask_shift=c["probes"]*(20+16), tt_mask_shift_writes=c["writes"]*(20+16),
                 quiet_update=c["quiet"]*16)
    return dict(counts=c, clocks=parts, pct={k: round(100*n/(ticks*lab.TICK), 5) for k, n in parts.items()})


def links(folder):
    code, _ = sweep.dump(folder)
    names = ("pick_best_move_m68k", "see_ge", "imprint", "tt_probe", "partition_ch")
    windows = {name: [code[i-8:i+4] for i, (_, sym, text) in enumerate(code)
                      if sym in ("ab_entry", "q_entry") and text.endswith(" <"+name+">")]
               for name in names}
    # Keep long compiler-generated bodies in scratch for inspection only.
    for sym in ("ab_entry", "q_entry", *names):
        (OUT/(sym+".txt")).write_text("".join(f"{pc:x} {t}\n" for pc, s, t in code if s == sym))
    return dict(windows=windows, kernels={n: checks.normalized(folder, n) for n in names})


if __name__ == "__main__":
    init()
    panel = base(PLAYER)[1]
    folder = baseline(PLAYER)
    exe, stats = observe(folder/"heracles", panel)
    costs = price(stats, panel["ticks"])
    print(costs, flush=True)
    linked = links(folder)
    print({k: len(v) for k, v in linked["windows"].items()})
    save(OUT/"demand.json", dict(probe=exe, stats=stats, price=costs, linked=linked, panel=panel))
