"""Observe independent constraints on entering AB, horizon Q and checked Q."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from arena import LAB, OUT, PLAYER, base, baseline, checks, digest, edit, init, lab, save, sweep

FIELDS = ("rep brief fifty no_index p_under_h p_over scans visited hi_match lo_match true_rep "
          "material pawnless draw window change_lo change_hi cut outside wide tight p63").split()


def instrument(engine):
    s, b = engine/"search.c", engine/"board.c"
    b.write_text("static struct { unsigned "+", ".join(FIELDS)+"; } profile[3];\n"
                 "static unsigned site;\n#define PR profile[site]\n"+b.read_text())
    edit(b, "    if (hm >= 100) return 1;\n    if (hm < 4) return 0;", """
    ++PR.rep;
    if (hm >= 100) { ++PR.fifty; return 1; }
    if (hm < 4) { ++PR.brief; return 0; }
    PR.p_under_h += b->ply < hm;
    PR.p_over += b->ply >= MAX_GAME_HIST+4;""")
    edit(b, "    for (; i >= lim; i -= 2) {\n        if (b->hist_hash[i] == h && b->hist_hash_hi[i] == b->hash_hi) return 1;",
         """    if (i < lim) ++PR.no_index;
    else ++PR.scans;
    for (; i >= lim; i -= 2) {
        ++PR.visited;
        PR.lo_match += b->hist_hash[i] == h;
        PR.hi_match += b->hist_hash_hi[i] == b->hash_hi;
        if (b->hist_hash[i] == h && b->hist_hash_hi[i] == b->hash_hi) { ++PR.true_rep; return 1; }""")
    text = s.read_text()
    cond = "if (is_repetition_or_fifty(b) || is_insufficient_material(b)) return RC_DRAW_SCORE;"
    assert text.count(cond) == 2
    for i in (0, 1):
        text = text.replace(cond, f"""site = {i};
        if (is_repetition_or_fifty(b)) return RC_DRAW_SCORE;
        ++PR.material;
        PR.pawnless += !(b->pwcount[0] | b->pwcount[1]);
        if (is_insufficient_material(b)) {{ ++PR.draw; return RC_DRAW_SCORE; }}
        ++PR.window;
        PR.change_lo += alpha < -SCORE_MATE + ply;
        PR.change_hi += beta > SCORE_MATE - 1 - ply;
        PR.cut += (alpha >= beta || alpha >= SCORE_MATE - 1 - ply || beta <= -SCORE_MATE + ply);
        PR.outside += alpha < -28937 || beta > 28936 || alpha >= beta;
        PR.wide += beta-alpha > 1;
        PR.tight += beta-alpha == 1;
        PR.p63 += ply >= 63;""", 1)
    s.write_text(text)
    edit(s, "        if (is_repetition_or_fifty(b)) return 0;", "        site = 2; if (is_repetition_or_fifty(b)) return 0;")


def census(src, panel):
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        root = Path(d)
        instrument(shutil.copytree(src/"engine", root/"engine"))
        probe = root/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        fmt = " ".join(["%u"]*len(FIELDS))
        args = ", ".join("PR."+k for k in FIELDS)
        edit(probe, "    tt_free();", f'    for (site=0;site<3;++site) fprintf(stderr,"{fmt}\\n",{args});\n    tt_free();')
        exe = root/"observe"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *panel["build"]["flags"],
                "-I", root/"engine", probe, "-o", exe], check=True)
        stats = {}
        for key, n, lines in lab.panel():
            r = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            assert lab.hash_rows(r.stdout.splitlines()) == panel["suites"][key]["trace"]
            stats[key] = {name: dict(zip(FIELDS, map(int, row.split()), strict=True))
                          for name, row in zip(("horizon", "ab", "checked"), r.stderr.splitlines(), strict=True)}
        return digest(exe), stats


def total(stats):
    data = {}
    for name in ("horizon", "ab", "checked"):
        r = data[name] = sum((Counter(t[name]) for t in stats.values()), Counter())
        assert r["rep"] == sum(r[k] for k in ("brief", "fifty", "no_index", "scans"))
        assert r["window"] == r["material"]-r["draw"]
        if name != "checked":
            assert r["material"] == r["rep"]-r["fifty"]-r["true_rep"]
    return data


if __name__ == "__main__":
    init()
    panel = base(PLAYER)[1]
    path = baseline(PLAYER)
    exe, data = census(path/"heracles", panel)
    count = total(data)
    code, _ = sweep.dump(path)
    windows = {}
    for sym in ("ab_entry", "q_entry"):
        ins = [t for _, s, t in code if s == sym]
        windows[sym] = ins[:next(i for i, t in enumerate(ins) if "<g_mask>" in t)+6]
        (OUT/(sym+".txt")).write_text("\n".join(ins)+"\n")
    print(count)
    save(OUT/"trace.json", dict(exe=exe, source=digest(Path(__file__)), stats=data, counts=count,
                                panel=panel, windows=windows,
                                code={s: checks.normalized(path, s)["code"] for s in windows}))
