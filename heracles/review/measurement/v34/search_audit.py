"""Warm F3 combination: check the compact keys and trace the two mechanisms."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from lab import LAB, OUT, book, digest, edit, guarded
from v34.bench import trace

TEST = OUT/"solo-CONTH+SE"
REF = OUT/"f3-CONTH+SE"
FIELDS = ("lists", "quiets", "two_keys", "nonzero_context", "rewarded", "penalized",
          "singular_tests", "interrupted", "single", "double", "multi", "negative", "excluded_nodes")


def observer(tmp):
    src = tmp/"engine"
    shutil.copytree(TEST/"heracles/engine", src)
    shutil.copy(LAB/"trials/probe.c", src/"observer.c")
    s, h = src/"search.c", src/"continuation.h"
    edit(s, "AB_LINK SearchCtx g_ctx;", """AB_LINK SearchCtx g_ctx;
static uint16_t expected_key[MAX_PLY+2];
static unsigned hits[13], nested;""")
    edit(s, "            g_ctx.move_stack[ply] = MV_NONE;",
         "            g_ctx.move_stack[ply] = MV_NONE;\n            expected_key[ply+2] = 0;")
    edit(s, "                g_ctx.move_stack[ply] = m;\n#ifdef HERACLES_SB",
         """                g_ctx.move_stack[ply] = m;
                expected_key[ply+2] = ((b->sq[MV_TO88(m)] << 6) | MV_TO64(m)) << 5;
#ifdef HERACLES_SB""")
    edit(h, "    if (ply >= 2 && g_ctx.move_stack[ply-2]) *two = previous_key(a);",
         """    if (ply >= 2 && g_ctx.move_stack[ply-2]) *two = previous_key(a);
    if (*one != expected_key[ply+1] || *two != expected_key[ply]) abort();""")
    edit(h, "    reward_quiet(b, winner,", "    hits[4]++; hits[5] += n;\n    reward_quiet(b, winner,")
    edit(h, "    int pos = 0,", "    hits[0]++; hits[1] += count; if (one && two) hits[2] += count;\n    int pos = 0,")
    edit(h, "        if (one) value +=", "        int ordinary = value;\n        if (one) value +=")
    edit(h, "        value >>= 2;", "        hits[3] += value != ordinary;\n        value >>= 2;")
    edit(s, "            v = ab_entry(b,", """            unsigned start = node_count();
            ++hits[6]; ++nested;
            v = ab_entry(b,""")
    edit(s, """            if (g_ctx.stopped) return 0;
            if (v < sbeta)""", """            if (!--nested) hits[12] += node_count()-start;
            if (g_ctx.stopped) { ++hits[7]; return 0; }
            if (v < sbeta) ++hits[(!pv_node && v < sbeta-20) ? 9 : 8];
            else if (sbeta >= beta) ++hits[10];
            else if (ts >= beta) ++hits[11];
            if (v < sbeta)""")
    edit(src/"observer.c", "search_go(&b, &lim, &res);", """memset(hits, 0, sizeof hits);
        search_go(&b, &lim, &res);
        if (nested) abort();
        for (int j=0; j<13; j++) fprintf(stderr, "%u%c", hits[j], j==12 ? '\\n' : ' ');""")
    exe = tmp/"observer"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-DHERACLES_V33",
            src/"observer.c", "-o", exe], check=True)
    return exe


def audit():
    guarded()
    warm = OUT/"warm.json.gz"
    games = json.loads(gzip.decompress(warm.read_bytes()))
    assert len(games) == 64
    totals = {"cold": Counter(), "warm": Counter()}
    sha = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = observer(Path(tmp))
        for rec, fen in zip(games, book(18000, 18064)):
            for side, player in enumerate(rec["players"]):
                lines = ["!"+fen]
                for i, m in enumerate(rec["moves"]):
                    if i % 2 == side:
                        lines.append("?")
                    lines.append("+"+m)
                ref = trace(REF/"probe", 98304, lines)
                p = sp.run([exe, "98304"], input="\n".join(lines)+"\n", text=True,
                           capture_output=True, check=True)
                assert p.stdout.splitlines() == ref and len(p.stderr.splitlines()) == len(ref) == 6
                sha.update(p.stdout.encode())
                for i, row in enumerate(p.stderr.splitlines()):
                    counts = dict(zip(FIELDS, map(int, row.split()), strict=True))
                    dest = totals["warm" if i else "cold"]
                    dest.update(counts)
                    old, new = player["base"][i].split()[-4:], ref[i].split()[-4:]
                    dest.update(searches=1, nodes=int(new[3]), changed=int(old[0] != new[0]),
                                old_depth=int(old[2]), new_depth=int(new[2]))
    record = dict(warm_source=digest(warm), trace=sha.hexdigest(), reference=digest(REF/"probe"),
                  player=digest(TEST/"uci"), **totals)
    (OUT/"search_audit.json").write_text(json.dumps(record, indent=2)+"\n")
    print(record)


if __name__ == "__main__":
    audit()
