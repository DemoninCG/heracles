"""Value of resolving or continuing the first SEE scan before committing the frame."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from observe import HERE, LAB, OUT, PLAYER, base, digest, edit, guarded, lab, save
from arena import PARENT, extract

FIELDS = ("calls castle ep promo free scans pawn pawn_stop lva price_stop none accepted "
          "same_no_source unseen_xray different_lva aligned geometric king_only "
          "np np_first nonzero nonzero_first rays rays_first visits visits_first "
          "blocked blocked_first kings late_pawns rounds").split()

OBS = """
    ++f->scans;
    uint8_t opponent = b->side ^ 1;
    for (int j=0; j<b->npcount[opponent]; ++j) {
        uint8_t s = b->nplist[opponent][j];
        uint8_t mask = DELTA_ATK[128 + (int)s - to];
        f->aligned += mask != 0;
        f->geometric += !!(mask & PC_ATK_BIT[occ[s]]);
    }
    f->king_only += b->npcount[opponent] == 1;
    uint8_t old_pt = 7;
    uint8_t prior = find_lva(occ, b, to, opponent, &old_pt);
    uint8_t occ_pt = 7;
    uint8_t original = occ[from];
    occ[from] = PC_EMPTY;
    uint8_t next = find_lva(occ, b, to, opponent, &occ_pt);
    occ[from] = original;
    f->same_no_source += prior == next;
    f->unseen_xray += prior == SQ_NONE && next != SQ_NONE;
    f->different_lva += prior != next && prior != SQ_NONE;
    f->none += next == SQ_NONE;
    f->pawn += occ_pt == PT_PAWN;
    f->pawn_stop += occ_pt == PT_PAWN && swap > 100;
    f->lva += next != SQ_NONE;
    f->price_stop += occ_pt != PT_KING && next != SQ_NONE && SEE_VAL[occ_pt] < swap;
    running = f;
    first_scan = 1;
"""


def instrument(engine):
    s, b = engine/"search.c", engine/"board.c"
    text = s.read_text()
    assert text.count("see_ge(b, ") == 5
    for i in range(5):
        text = text.replace("see_ge(b, ", f"observe_first({i}, b, ", 1)
    s.write_text(text)
    b.write_text("static struct metrics { unsigned "+", ".join(FIELDS)+"; } per_site[5], *running;\n"
                 "static int first_scan;\n"+b.read_text())
    edit(b, "int see_ge(const Board *b, HMove m, int16_t threshold)\n{",
         """static int observe_first(int site, const Board *b, HMove m, int16_t threshold)
{
    struct metrics *f = &per_site[site];
    ++f->calls;
    f->ep += MV_FLAGS(m) == MF_EP;
    f->promo += MV_IS_PROMO(m);
    if (running || MV_FLAGS(m) == MF_EP || MV_IS_PROMO(m) || threshold > 0) abort();""")
    edit(b, "    if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) return (0 >= threshold);",
         "    if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) { ++f->castle; return (0 >= threshold); }")
    edit(b, "    if (swap <= 0) return 1; /* Even if attacker is captured for free, still >= threshold! */",
         """    if (swap <= 0) { ++f->free; return 1; }
"""+OBS)
    edit(b, "        uint8_t lva_sq = find_lva(occ, b, to, side, &lva_pt);",
         """        uint8_t lva_sq = find_lva(occ, b, to, side, &lva_pt);
        ++f->rounds;
        if (first_scan && (lva_sq != next || lva_pt != occ_pt)) abort();
        f->kings += lva_pt == PT_KING;
        f->late_pawns += !first_scan && lva_pt == PT_PAWN;
        first_scan = 0;""")
    edit(b, "    return res;\n}\n#endif\n\n/* Fast pseudo-legal",
         """    if ((next == SQ_NONE && !res) || (occ_pt == PT_PAWN && SEE_VAL[PT_PAWN] <
         SEE_VAL[att_pt] - SEE_VAL[vic_pt] + threshold && res)) abort();
    f->accepted += res;
    running = NULL;
    return res;
}
#endif

/* Fast pseudo-legal""")
    for field, line in (
        ("np", "            int16_t psq = (int16_t)(*np++);"),
        ("nonzero", "                uint8_t pc = occ[psq];"),
        ("rays", "                            int8_t step = DELTA_STEP[128 + sq16 - psq];"),
        ("visits", "                                if (occ[cur] != PC_EMPTY) goto see_blocked;"),
    ):
        text = b.read_text()
        at = text.index(line, text.index("find_lva("))
        b.write_text(text[:at]+f"if (running) {{ ++running->{field}; running->{field}_first += first_scan; }}\n"+text[at:])
    marker = "if (occ[cur] != PC_EMPTY) goto see_blocked;"
    edit(b, marker, "if (occ[cur] != PC_EMPTY) { if (running) { ++running->blocked; "
         "running->blocked_first += first_scan; } goto see_blocked; }")


def measure(player):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, flags = extract(player, PARENT, root/"input")
        instrument(src/"engine")
        probe = root/"probe.c"
        shutil.copy(LAB/"trials/probe.c", probe)
        fmt = " ".join(["%u"]*len(FIELDS))
        args = ", ".join("per_site[i]."+k for k in FIELDS)
        edit(probe, "    tt_free();", f'    for (int i=0;i<5;++i) fprintf(stderr, "{fmt}\\n", {args});\n    tt_free();')
        exe = root/"observe"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *flags, "-I", src/"engine",
                probe, "-o", exe], check=True)
        panel = base(player)[1]
        suites = {}
        for suite, n, lines in lab.panel():
            result = sp.run([exe, str(n)], input="\n".join(lines)+"\n", capture_output=True, text=True, check=True)
            assert lab.hash_rows(result.stdout.splitlines()) == panel["suites"][suite]["trace"]
            sites = [dict(zip(FIELDS, map(int, line.split()), strict=True)) for line in result.stderr.splitlines()]
            assert len(sites) == 5
            for f in sites:
                assert f["calls"] == f["castle"]+f["free"]+f["scans"]
                assert f["none"]+f["lva"] == f["scans"]
                assert f["scans"] == f["unseen_xray"]+f["same_no_source"]+f["different_lva"]
            suites[suite] = sites
        return dict(player=player, source=digest(HERE/"first.py"), probe=digest(exe), suites=suites)


def report(record):
    totals = [sum(map(Counter, group), Counter()) for group in zip(*record["suites"].values(), strict=True)]
    for k, v in zip(("qtt", "q", "good", "quiet", "bad"), totals, strict=True):
        print(k, {f: v[f] for f in ("calls", "free", "none", "pawn_stop", "price_stop", "unseen_xray")})
    print("Total", sum(totals, Counter()))


if __name__ == "__main__":
    guarded()
    OUT.mkdir(exist_ok=True)
    counts = measure(PLAYER)
    report(counts)
    save(OUT/"first.json", counts)
