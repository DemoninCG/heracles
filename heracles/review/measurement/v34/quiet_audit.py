"""Q3: distinguish the score, decision and cache effects of a predicted cutoff."""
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

ARMS = {"stock": 0, "clip_true": 1, "force_false": 2, "both": 3, "omit_store": 4, "q32": 7}
N = 98304


def observer(tmp):
    src = tmp/"engine"
    shutil.copytree(OUT/"q32/heracles/engine", src)
    h, probe = src/"quiet.h", src/"probe.c"
    shutil.copy(LAB/"trials/probe.c", probe)
    edit(h, "static inline Score quiet_stand", """static unsigned mask, skips, wrong, severe;
static inline Score quiet_stand""")
    edit(h, "if (score >= beta + Q_MARGIN) return beta;", """if (score >= beta + Q_MARGIN) {
                /* This is a cache miss. Score it in all arms; only the
                 * final cache entry and value returned to Q vary. */
                EvalEntry saved = *e;
                Score actual = eval_position(b);
                if (e->key16 != (b->hash_hi | 1u) || actual != e->score) abort();
                skips++;
                wrong += actual < beta;
                severe += actual <= beta-100;
                if (mask & 4) g_eval_tt[b->hash & EVAL_TT_MASK] = saved;
                return (mask & (actual >= beta ? 1 : 2)) ? beta : actual;
            }""")
    edit(probe, "search_go(&b, &lim, &res);", r"""mask = atoi(argv[2]);
        skips = wrong = severe = 0;
        search_go(&b, &lim, &res);
        fprintf(stderr, "%u %u %u\n", skips, wrong, severe);""")
    flags = json.loads((OUT/"q32/manifest.json").read_text())["flags"]
    exe = tmp/"observer"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, probe, "-o", exe], check=True)
    return exe


def audit():
    guarded()
    warm = OUT/"warm.json.gz"
    games = json.loads(gzip.decompress(warm.read_bytes()))
    assert [r["line"] for r in games] == list(range(18000, 18064))
    totals = {k: {a: Counter() for a in ARMS} for k in ("cold", "warm")}
    hashes = {a: hashlib.sha256() for a in ARMS}
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = observer(Path(tmp))
        for game, fen in zip(games, book(18000, 18064)):
            for side, player in enumerate(game["players"]):
                lines = ["!"+fen]
                for i, move in enumerate(game["moves"]):
                    if i % 2 == side:
                        lines.append("?")
                    lines.append("+"+move)
                stock = player["base"]
                deployed = trace(OUT/"q32/probe", N, lines)
                for arm, mask in ARMS.items():
                    p = sp.run([exe, str(N), str(mask)], input="\n".join(lines)+"\n",
                               text=True, capture_output=True, check=True)
                    rows = p.stdout.splitlines()
                    counts = [list(map(int, s.split())) for s in p.stderr.splitlines()]
                    assert len(rows) == len(counts) == len(stock) == len(deployed) == 6
                    if arm == "stock":
                        assert rows == stock and counts == [q[10:13] for q in player["q"]]
                    elif arm == "q32":
                        assert rows == deployed
                    hashes[arm].update(p.stdout.encode())
                    for j, row in enumerate(rows):
                        s, q, a = [v.split()[-4] for v in (stock[j], deployed[j], row)]
                        skips, wrong, severe = counts[j]
                        totals["warm" if j else "cold"][arm].update(
                            searches=1, skips=skips, wrong=wrong, short_by_100=severe,
                            traces_vs_stock=int(row != stock[j]), traces_vs_q32=int(row != deployed[j]),
                            moves_vs_stock=int(a != s), moves_vs_q32=int(a != q),
                            follows_q32=int(s != q and a == q), third_move=int(s != q and a not in (s, q)))
    result = dict(warm_source=digest(warm), probe=digest(OUT/"q32/probe"),
                  traces={k: h.hexdigest() for k, h in hashes.items()}, **totals)
    print(result)
    (OUT/"quiet_audit.json").write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    audit()
