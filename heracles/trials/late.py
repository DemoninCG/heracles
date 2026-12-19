#!/usr/bin/env python3
"""Stress the cache with reversible suffixes from already played control games."""
import argparse
import json
import multiprocessing as mp
import subprocess
import statistics
import chess
from measure import HOME, OUT, HeraclesMacWorker
from reference import late_lines


def sample():
    rows = []
    for path in sorted((OUT/"pairs/control-cost").glob("[0-9]*.json")):
        pair = json.loads(path.read_text())
        # One late position per family. Use the first eligible leg, not its result.
        for leg in pair["games"]:
            moves = pair["prefix"] + [r["move"] for r in leg["turns"]]
            board = chess.Board()
            for i, uci in enumerate(moves):
                if i >= 130 and board.halfmove_clock >= 8 and board.legal_moves.count() > 1:
                    rows.append(moves[:i])
                    break
                board.push_uci(uci)
            else:
                continue
            break
        if len(rows) == 32:
            break
    assert len(rows) == 32
    return rows


def run(task):
    name, rows, nodes, guest, audit = task
    dst = OUT/name
    flags = json.loads((dst/"manifest.json").read_text())["flags"]
    if name == "S":
        flags.append("-DRELEASE_PROBE")
    if audit:
        flags += ["-DAUDIT_PROOF", "-I", HOME/"trials"]
    exe = dst/("late-audit" if audit else "late")
    subprocess.run(["gcc", "-O3", "-Wall", "-Wextra", "-std=c99", *flags, "-I", dst/"heracles/engine",
                    HOME/"trials/probe.c", "-o", exe], check=True)
    # Play the actual line so ordered repetition history survives.
    lines = late_lines(rows)
    host = subprocess.check_output([exe, str(nodes)], input="\n".join(lines)+"\n", text=True).splitlines()
    assert len(host) == len(rows)*3
    ticks = []
    if guest:
        w = HeraclesMacWorker(str(dst/"mac.dsk"))
        try:
            for line in lines:
                if line.startswith("!"):
                    w.reset_snapshot()
                    w.new_game()
                elif line.startswith("+"):
                    w.play_move(line[1:])
                else:
                    r = w.search(0, 0, max_nodes=nodes)
                    got = [str(r[k]) for k in ("move","score","depth","nodes")]
                    assert got == host[len(ticks)].split()[-4:], (name,len(ticks),got,host[len(ticks)])
                    ticks.append(r["ticks"])
        finally:
            w.close()
    print(name, "late", len(rows), "depths", [round(statistics.mean(int(r.split()[-2])
          for r in host[i::3]), 3) for i in range(3)], "counts", sum(int(r.split()[-1]) for r in host),
          "ticks", sum(ticks), flush=True)
    out = dst/f"late-{nodes}.json"
    if out.exists():
        prev = json.loads(out.read_text())
        assert prev["rows"] == rows and prev["host"] == host
        if not guest:
            return
    out.write_text(json.dumps(dict(rows=rows, host=host, ticks=ticks)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("builds", nargs="+")
    ap.add_argument("--mac", action="store_true")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--nodes", type=int, default=102400)
    args = ap.parse_args()
    cases = sample()
    with mp.Pool(min(5,len(args.builds))) as pool:
        pool.map(run, [(a, cases, args.nodes, args.mac, args.audit) for a in args.builds])
