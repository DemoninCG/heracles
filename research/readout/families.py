"""Select learning histories without consulting any engine."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import sys
from zipfile import ZipFile

import chess
import chess.pgn

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / "live"
sys.path.insert(0, str(LIVE))
from positions import canonical, read, write
from openings import exclusion, fetch, NAMES

SPLIT = {"fit":4096, "valid":512, "measure":512}
SEED = 2026122704


def exclude():
    roots, clusters = exclusion()
    for name in NAMES:
        for row in read(LIVE / "matches" / f"{name}.jsonl.gz"):
            b = chess.Board()
            for mv in row["moves"][:6]:
                b.push_uci(mv)
            clusters.add(canonical(b))
            roots.add(canonical(chess.Board(row["fen"])))
    return roots, clusters


def main():
    folder = HERE / "data"
    folder.mkdir(exist_ok=True)
    if (folder/"manifest.json").exists():
        raise SystemExit("Corpus already frozen")
    used, clusters = exclude()
    roots = set()
    rng = random.Random(SEED)
    groups = defaultdict(list)
    manifest = dict(seed=SEED, exclusions=[len(used),len(clusters)], inputs={}, splits={})
    # Process packs of five. Extend only if the legal, independent pool is too small.
    for high in (1577, 1572, 1567, 1562):
        issues = list(range(high, high-5, -1))
        with ThreadPoolExecutor(2) as pool:
            files = list(pool.map(fetch, issues))
        for issue, path in zip(issues, files, strict=True):
            n = 0
            reasons = Counter()
            with ZipFile(path) as z, io.TextIOWrapper(z.open(f"twic{issue}.pgn"),encoding="latin1") as f:
                while g := chess.pgn.read_game(f):
                    n += 1
                    if g.errors or g.board().fen() != chess.STARTING_FEN:
                        reasons["bad"] += 1
                        continue
                    moves = list(g.mainline_moves())
                    if len(moves) < 26:
                        reasons["short"] += 1
                        continue
                    b = chess.Board()
                    for m in moves[:6]:
                        b.push(m)
                    cluster = canonical(b)
                    if cluster in clusters or len(groups[cluster]) >= 6:
                        reasons["cluster"] += 1
                        continue
                    for m in moves[6:8]:
                        b.push(m)
                    family = canonical(b)
                    if family in roots:
                        reasons["family"] += 1
                        continue
                    for length in rng.sample(range(16, min(160,len(moves))), min(24,len(moves)-16)):
                        p = b.copy()
                        for m in moves[8:length]:
                            p.push(m)
                        tag = canonical(p)
                        if tag in used or p.legal_moves.count() < 2 or p.is_game_over(claim_draw=True):
                            continue
                        groups[cluster].append(dict(game=[issue,n], past=[m.uci() for m in moves[:length]],
                                                    fen=p.fen()))
                        roots.add(family)
                        used.add(tag)
                        reasons["accepted"] += 1
                        break
                    else:
                        reasons["position"] += 1
            manifest["inputs"][path.name] = [hashlib.sha256(path.read_bytes()).hexdigest(), n, dict(reasons)]
            print(issue, "eligible",reasons["accepted"],"running total",len(roots),flush=True)
        if high <= 1572 and len(roots) >= sum(SPLIT.values()) + 18:
            break
    if len(roots) < sum(SPLIT.values()) + 18:
        raise ValueError("Need more families")
    group_list = [(i, rows) for i, rows in enumerate(groups.values()) if rows]
    rng.shuffle(group_list)
    for label, target in SPLIT.items():
        data = []
        while len(data) < target:
            group, rows = group_list.pop()
            data.extend(dict(cluster=group,**r) for r in rows[:target-len(data)])
        rng.shuffle(data)
        dest = folder / f"{label}.jsonl.gz"
        write(dest, [dict(id=i,**r) for i,r in enumerate(data)])
        manifest["splits"][label] = dict(n=len(data), clusters=len({r['cluster']for r in data}),
                                        sha=hashlib.sha256(gzip.decompress(dest.read_bytes())).hexdigest())
    with (folder / "manifest.json").open("x") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
