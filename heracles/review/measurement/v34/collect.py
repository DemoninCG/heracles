"""Generate training and check boards from actual warm 3.3 visits, with trace parity."""
from collections import Counter
import gzip
import json
import multiprocessing as mp
from pathlib import Path
import random
import subprocess as sp

from lab import HERE, LAB, OUT, book, digest, edit, guarded, source
from warm import play, N

DATA = OUT/"N1"
BIG = Path("/home/corban/heracles-tune-data/sf")
SEED = 20261220


def compile_sampler():
    src = source(DATA)/"engine"
    probe = DATA/"probe.c"
    probe.write_bytes((LAB/"trials/probe.c").read_bytes())
    flags = ["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DRELEASE_PROBE", "-I", src, "-I", HERE, probe]
    sp.run([*flags, "-o", DATA/"play"], check=True)
    s = src/"search.c"
    edit(probe, "search_go(&b, &lim, &res);", "search_go(&b, &lim, &res); emit();")
    edit(s, "/* Modes 1 and 2", '#include "sample.h"\n/* Modes 1 and 2')
    edit(s, "static_eval = eval_position(b);", "static_eval = eval_position(b); visit(b, UNIFORM);")
    edit(s, "if (eval - rfp_margin >= beta) {",
         "if (g_ctx.eval_stack[ply] != SCORE_NONE && abs(eval-rfp_margin-beta) <= 24) visit(b, NEAR);\n"
         "            if (eval - rfp_margin >= beta) {")
    edit(s, "                if (sc > best_score) {",
         "                if (best_move && m != best_move && abs(sc-best_score) <= 24 && abs(sc) < SCORE_MATE_IN_MAX)\n"
         "                    rivals(b, best_move, m);\n                if (sc > best_score) {")
    sp.run([*flags, "-o", DATA/"sample"], check=True)


def gather(task):
    line, fen = task
    moves, refs = play(DATA/"play", fen)
    rows = []
    for side in range(2):
        commands = ["!"+fen]
        for j, mv in enumerate(moves):
            if side == j % 2:
                commands.append("?")
            commands.append("+"+mv)
        run = sp.run([DATA/"sample", str(N)], text=True, input="\n".join(commands)+"\n",
                     capture_output=True, check=True)
        assert run.stdout.splitlines() == refs[side]
        for row in run.stderr.splitlines():
            turn, kind, first, other = row.split("|")
            assert int(turn) in range(2, 7)
            fields = [" ".join(f.split()[:4]) for f in (first, other) if f]
            assert len(fields) == 1+(kind == "2")
            rows.append([side, int(turn), int(kind), *fields])
    return dict(line=line, moves=moves, refs=refs, rows=rows)


def identity(fen):
    return " ".join(fen.split()[:2])


def split(records):
    seen = set()
    rng = random.Random(SEED)
    stats = {}
    for name, games, n in (("check", records[144:], 4096), ("warm", records[:144], 65536)):
        # Randomize whole reservoir entries, keeping sibling boards together.
        pool = [(r["line"], *row) for r in games for row in r["rows"]]
        rng.shuffle(pool)
        counts, selected = Counter(), []
        for line, side, turn, kind, *fens in pool:
            keys = list(map(identity, fens))
            if len(set(keys)) != len(keys) or seen.intersection(keys) or len(selected)+len(keys) > n:
                continue
            seen.update(keys)
            counts[kind] += len(fens)
            selected.extend(f"{line}:{side}:{turn}:{kind}|{fen}\n" for fen in fens)
            if len(selected) == n:
                break
        assert len(selected) == n
        (DATA/f"{name}.txt").write_text("".join(selected))
        stats[name] = dict(counts=counts, lines=[games[0]["line"], games[-1]["line"]+1])
    for name, part, n in (("old", "00", 65536), ("common", "01", 458752), ("prior", "02", 4096)):
        path = BIG/f"big_avg_part{part}.epd"
        target = DATA/(name+".txt" if name == "old" else name+".epd")
        count = 0
        with path.open() as src, target.open("w") as out:
            for j, row in enumerate(src):
                if part == "02" and j < 16384:
                    continue
                fen = row.split(" | ", 1)[0]
                if identity(fen) in seen:
                    continue
                seen.add(identity(fen))
                out.write(f"{j}|{fen}\n" if name == "old" else row)
                count += 1
                if count == n:
                    break
        assert count == n
        stats[name] = dict(file=path.name, through=j, count=count)
    stats.update(searches=sum(len(r["moves"]) for r in records),
                 hashes={p.name: digest(p) for p in DATA.iterdir()
                         if p.name in ("sample", "play", "visits.gz", "old.txt", "common.epd",
                                       "warm.txt", "check.txt", "prior.epd")})
    (DATA/"sample.json").write_text(json.dumps(stats, indent=2)+"\n")
    print(stats, flush=True)


def collect():
    guarded()
    DATA.mkdir(exist_ok=True)
    path = DATA/"visits.gz"
    if not path.exists():
        compile_sampler()
        with mp.Pool(12) as pool:
            records = pool.map(gather, enumerate(book(15000, 15160), 15000))
        path.write_bytes(gzip.compress(json.dumps(records, separators=(",", ":")).encode(), mtime=0))
    split(json.loads(gzip.decompress(path.read_bytes())))


if __name__ == "__main__":
    collect()
