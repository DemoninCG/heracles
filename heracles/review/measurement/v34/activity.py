"""Compare CORR cell accesses and measure changes to 3.3's warm submissions."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from lab import LAB, OUT, book, digest, edit, guarded

N = 98304
# Per-search rolling fingerprints include both indices and the corresponding
# cell values before each read and after each update, including zero bonuses.
OBSERVER = """
static uint64_t arm_hash;
static unsigned accesses[2];
static inline void record_cell(int update, int ply, int side, int key, int ci,
                               int pawn, int cont, int raw, int extra)
{
    const uint16_t event[] = {update, ply, side, key, ci, pawn, cont, raw, extra};
    ++accesses[update];
    for (unsigned i=0; i<9; ++i)
        arm_hash = (arm_hash ^ event[i]) * UINT64_C(1099511628211);
}
"""


def build(folder, arm):
    src = folder/arm
    shutil.copytree(OUT/arm/"heracles/engine", src)
    flags = json.loads((OUT/arm/"manifest.json").read_text())["flags"]
    probe = src/"activity.c"
    shutil.copy(LAB/"trials/probe.c", probe)
    edit(probe, "search_go(&b, &lim, &res);", """arm_hash = UINT64_C(14695981039346656037);
        accesses[0] = accesses[1] = 0;
        search_go(&b, &lim, &res);
        fprintf(stderr, "%u %u %016llx\\n", accesses[0], accesses[1], (unsigned long long)arm_hash);""")
    s = src/"search.c"
    edit(s, "AB_LINK SearchCtx g_ctx;", "AB_LINK SearchCtx g_ctx;\n"+OBSERVER)
    if arm == "full":
        header, key, ctx = s, "SB_PKEY(b, ply) & 16383", "g_sb.corr_"
        update = "if (ci >= 0) corr_grav(&g_sb.corr_cont[side][ci], bonus);"
    else:
        header, key, ctx = src/"correction.h", "b->acc->pawn_key", "correction."
        edit(header, "    if (!bonus) return;", "")
        update = "if (ci >= 0) gravity(&correction.cont[b->side][ci], bonus, magnitude);"
    args = (f"ply, b->side, {key}, ci, {ctx}pawn[b->side][{key}], "
            f"ci < 0 ? 0 : {ctx}cont[b->side][ci], raw")
    read = "if (raw >= SCORE_MATE_IN_MAX || raw <= -SCORE_MATE_IN_MAX) return raw;"
    edit(header, read, f"record_cell(0, {args}, c);\n    "+read)
    edit(header, update, update+f"\n    record_cell(1, {args}, bonus);")
    exe = src/"activity"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, "-DC3_CHECK",
            "-DSB_CHECK_PKEY", probe, "-o", exe], check=True)
    return exe


def observe():
    guarded()
    path = OUT/"warm.json.gz"
    games = json.loads(gzip.decompress(path.read_bytes()))
    assert len(games) == 64
    totals, changes = Counter(), {}
    fingerprints = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exes = {arm: build(Path(tmp), arm) for arm in ("full", "fast")}
        for game, fen in zip(games, book(18000, 18064)):
            for side, ref in enumerate(game["players"]):
                sequence = ["!"+fen]
                for i, move in enumerate(game["moves"]):
                    if side == i % 2:
                        sequence.append("?")
                    sequence.append("+"+move)
                data = "\n".join(sequence)+"\n"
                for arm, exe in exes.items():
                    result = sp.run([exe, str(N)], input=data, text=True, capture_output=True, check=True)
                    assert result.stdout.splitlines() == ref["full"]
                    if arm == "full":
                        expected = result.stderr
                    else:
                        assert result.stderr == expected, (game["line"], side)
                assert len(expected.splitlines()) == 6
                fingerprints.update(expected.encode())
                for line in expected.splitlines():
                    reads, updates, _ = line.split()
                    totals.update(searches=1, reads=int(reads), updates=int(updates))
                for arm in ("main", "exactq", "q32", "q32p"):
                    control = ref["base" if arm.startswith("q") else "full"]
                    rows = sp.check_output([OUT/arm/"probe", str(N)], input=data, text=True).splitlines()
                    assert len(rows) == len(control)
                    rec = changes.setdefault(arm, Counter())
                    for row, old in zip(rows, control):
                        a, b = row.split()[-4:], old.split()[-4:]
                        rec.update(searches=1, traces=int(row != old), moves=int(a[0] != b[0]),
                                   scores=int(a[1] != b[1]), depths=int(a[2] != b[2]))
    record = dict(warm=digest(path), fingerprints=fingerprints.hexdigest(), exact=totals, changes=changes)
    print(record)
    (OUT/"activity.json").write_text(json.dumps(record, indent=2)+"\n")


if __name__ == "__main__":
    observe()
