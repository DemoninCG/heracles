#!/usr/bin/env python3
"""Compare full host iteration traces, Mac fixed-work submissions and guest ticks."""
import argparse
import json
import multiprocessing as mp
from pathlib import Path
import subprocess
import sys

from build import HOME, OUT
sys.path.insert(0, str(HOME / "match"))
from mac_driver import HeraclesMacWorker

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def deck(name):
    return [json.loads(l) for l in (OUT / "decks" / (name + ".jsonl")).read_text().splitlines()]


def probe(name, lines, nodes):
    dst = OUT / name
    manifest = json.loads((dst / "manifest.json").read_text())
    subprocess.run(["gcc", "-O3", "-std=c99", *manifest["flags"], "-I", dst / "heracles/engine",
                    HOME / "trials/probe.c", "-o", dst / "probe"], check=True)
    return subprocess.check_output([dst / "probe", str(nodes)], input="\n".join(lines) + "\n",
                                   text=True).splitlines()


def measure(task):
    name, lines, nodes, guest = task
    dst = OUT / name
    host = probe(name, lines, nodes)
    answers = []
    if guest:
        w = HeraclesMacWorker(str(dst / "mac.dsk"))
        try:
            assert w.tt_bytes == 1536 * 1024, w.tt_bytes
            for line in lines:
                if line.startswith("+"):
                    w.play_move(line[1:])
                    continue
                if line != "?":
                    w.reset_snapshot()
                    w.new_game()
                    w.set_fen(line)
                move = w.search(0, 0, max_nodes=nodes)
                signature = " ".join(str(move[k]) for k in ("move", "score", "depth", "nodes"))
                expected = host[len(answers)].split()[-4:]
                if signature.split() != expected:
                    raise ValueError((name, len(answers), line, signature, expected))
                answers.append(move)
        finally:
            w.close()
    results = dict(nodes=nodes, lines=lines, host=host, guest=answers)
    (dst / f"trace-{nodes}-{len(host)}.json").write_text(json.dumps(results))
    return name, host, answers


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("builds", nargs="+")
    ap.add_argument("--nodes", type=int, default=102400)
    ap.add_argument("--count", type=int, default=32)
    ap.add_argument("--warm", type=int, default=0, help="Additional consecutive turns per build")
    ap.add_argument("--host", action="store_true")
    ap.add_argument("--equal", action="store_true")
    args = ap.parse_args()
    train = deck("train")
    # Across the full material range rather than just opening searches.
    pool = sorted(train[:400], key=lambda row: sum(c.isalpha() for c in row["fen"].split()[0]))
    lines = [pool[i * len(pool) // args.count]["fen"] for i in range(args.count)]
    for row in train[400:400 + args.warm]:
        lines += [row["opening"], "+" + row["moves"][10], "+" + row["moves"][11], "?",
                  "+" + row["moves"][12], "+" + row["moves"][13], "?"]
    with mp.Pool(min(6, len(args.builds))) as pool:
        runs = pool.map(measure, [(name, lines, args.nodes, not args.host) for name in args.builds])
    for name, host, answers in runs:
        diff = sum(a != b for a, b in zip(runs[0][1], host))
        if args.equal:
            assert not diff, (name, diff)
        ticks = sum(a["ticks"] for a in answers)
        n = sum(int(line.split()[-1]) for line in host)
        print(name, len(host), "trace differences", diff, "nodes", n, "ticks", ticks,
              "NPS", round(n * 60 / ticks, 2) if ticks else "-",
              "mean depth", round(sum(int(line.split()[-2]) for line in host) / len(host), 3))
