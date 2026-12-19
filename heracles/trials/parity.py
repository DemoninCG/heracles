#!/usr/bin/env python3
"""Replay guest logs on the host with exogenous stops and identical played lines."""
import argparse
import json
import multiprocessing as mp
import subprocess

from measure import OUT, HOME, START, HeraclesMacWorker


def replay(task):
    idx, leg, side, exe, prefix, game, repaired = task
    lines = ["!"+START] + ["+"+m for m in prefix]
    expected = []
    for ply, turn in enumerate(game["turns"]):
        if (game["white"] ^ (ply & 1)) == side:
            n = turn["nodes"]
            # Hard polls only run at multiples of 64; forced moves have
            # their own shortcut disabled under a fixed-depth request.
            if n == 1 or (not n%64 and turn["ticks"] >= turn["hard"]):
                lines.append(f"? {n} 0")
            else:
                lines.append(f"? 0 {turn['depth']}")
            expected.append((ply, [str(turn[k]) for k in ("move","score","depth","nodes")]))
        lines.append("+"+turn["move"])
    host = subprocess.check_output([exe,"102400"], input="\n".join(lines)+"\n", text=True)
    if repaired:
        # A fixed build may choose different moves. Feed both versions the
        # recorded game regardless, and compare corrected guest to host.
        w = HeraclesMacWorker(str(OUT/repaired/"mac.dsk"))
        try:
            w.new_game()
            k = 0
            for token in lines[1:]:
                if token[0] == "+":
                    w.play_move(token[1:])
                else:
                    _, n, d = token.split()
                    # The driver also uses hard_ticks for its host-side
                    # timeout. A depth replay can exceed 36k guest ticks.
                    reply = w.search(0,1000000,max_nodes=int(n),max_depth=int(d))
                    assert reply["ticks"] < 1000000
                    expected[k] = expected[k][0], [str(reply[f]) for f in ("move","score","depth","nodes")]
                    k += 1
        finally:
            w.close()
    for line, (ply, want) in zip(host.splitlines(), expected, strict=True):
        got = line.split()[-4:]
        if want != got:
            return len(expected), (idx, leg, side, ply, want, got)
    return len(expected), None


def check(run, workers, sides, repaired):
    base = OUT/"pairs"/run
    cfg = json.loads((base/"manifest.json").read_text())["args"]
    assert not cfg["nodes"]
    report = base/("parity-"+"".join(map(str,sides))+".json")
    if repaired:
        failed = {tuple(row[:3]) for row in json.loads(report.read_text())}
        report = report.with_name(report.stem+"-"+repaired+".json")
    tasks = []
    for side in sides:
        name = repaired or cfg["engines"][side]
        dst = OUT/name
        flags = json.loads((dst/"manifest.json").read_text())["flags"]
        if name == "S":
            flags.append("-DRELEASE_PROBE")
        exe = base/f"replay-{name}-{side}"
        subprocess.run(["gcc", "-std=c99", "-O3", *flags, "-I", dst/"heracles/engine",
                        HOME/"trials/probe.c", "-o", exe], check=True)
        for f in sorted(base.glob("[0-9]*.json")):
            row = json.loads(f.read_text())
            for i, game in enumerate(row["games"]):
                if not repaired or (row["idx"],i,side) in failed:
                    tasks.append((row["idx"], i, side, exe, row["prefix"], game, repaired))
    assert tasks
    with mp.Pool(workers) as pool:
        results = pool.map(replay,tasks)
    errors = [m for n,m in results if m]
    print(run, len(tasks), "sides", sum(n for n,m in results), "searches",
          len(errors), "games with differences", errors[:5])
    report.write_text(json.dumps(errors))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--sides", nargs="+", type=int, default=[0,1])
    ap.add_argument("--repaired", help="Guest/host comparison on previously divergent legs")
    check(**vars(ap.parse_args()))
