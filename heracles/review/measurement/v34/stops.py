"""Replay the two Mac players' actual stops in their own C engines, one game at a time."""
import json
import multiprocessing as mp

from lab import OUT, digest, guarded
from v34.bench import trace


def play(task):
    line, fen, game, player, exe = task
    commands = ["!"+fen]
    want = []
    for ply, turn in enumerate(game["turns"]):
        who, _, _, move, depth, nodes, _, _, value, stopped = turn
        if who == player:
            # Forced replies use a separate path disabled by a depth request.
            if stopped or nodes == 1:
                commands.append(f"? {nodes} 0")
            else:
                assert depth > 0
                commands.append(f"? 0 {depth}")
            want.append((ply, [move, str(value), str(depth), str(nodes)]))
        if ply < game["plies"]:
            commands.append("+"+move)
    for (ply, expected), row in zip(want, trace(exe, 0, commands), strict=True):
        got = row.split()[-4:]
        if got != expected:
            raise ValueError((line, game["a_white"], ply, expected, got))
    return player, len(want)


def check(stage="R3"):
    guarded()
    path = OUT/(stage+".jsonl")
    result = json.loads((OUT/(stage+".json")).read_text())
    assert digest(path) == result["ledger"]
    names = [result["test"], "base"]
    jobs, probes = [], []
    for i, name in enumerate(names):
        folder = OUT/name
        exe = folder/"probe"
        jit = json.loads((folder/"jit.json").read_text())
        assert jit["host"] == digest(exe)
        probes.append(jit["host"])
        for row in map(json.loads, path.read_text().splitlines()[1:]):
            jobs.extend((row["line"], row["fen"], game, i, exe) for game in row["games"])
    assert len(jobs) == result["pairs"]*4
    turns = [0, 0]
    with mp.Pool(12) as pool:
        for who, count in pool.imap_unordered(play, jobs):
            turns[who] += count
    assert turns == [r["turns"] for r in result["audit"]]
    report = dict(match=stage, games=len(jobs)//2, players=names, probes=probes, turns=turns,
                  source=result["ledger"])
    (OUT/(stage+"-stops.json")).write_text(json.dumps(report, indent=2)+"\n")
    print("Host replay matched the recorded stops:", report, flush=True)


if __name__ == "__main__":
    check()
