"""Replay the frozen 3.6 searches through the same UCI interface used for matches."""
import gzip
import json
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ENGINE = HERE / "build" / ("simple.exe" if os.name == "nt" else "simple")
RESULTS = HERE.parents[1] / "heracles/review/measurement/v35/speed/results"


def run(commands):
    result = subprocess.run(
        [ENGINE, "--trace"], input="\n".join([*commands, "quit", ""]), text=True,
        capture_output=True, check=True, timeout=180,
    )
    return result.stdout.splitlines(), result.stderr.splitlines()


def replay(suite):
    moves = []
    for line in suite["lines"]:
        if line.startswith("+"):
            moves.append(line[1:])
            continue
        if line != "?":
            yield "ucinewgame"
            fen = line.lstrip("!")
            moves = []
            if line.startswith("!"):
                continue
        yield "position fen " + fen + (" moves " + " ".join(moves) if moves else "")
        yield f"go nodes {suite['nodes']}"


def check_suite(suite):
    stdout, trace = run(replay(suite))
    expected = suite["expected"]
    if trace != expected:
        i = next((i for i, (a, b) in enumerate(zip(trace, expected)) if a != b),
                 min(len(trace), len(expected)))
        raise AssertionError(f"{suite['key']} search {i}: got {trace[i:i+1]}, "
                             f"expected {expected[i:i+1]}")
    moves = [s.split()[1] for s in stdout if s.startswith("bestmove ")]
    if moves != [s.split()[-4] for s in expected]:
        raise AssertionError(f"{suite['key']}: UCI and recorded submissions differ")
    return len(trace)


def main():
    stdout, trace = run(["uci", "isready", "position startpos", "go depth 7",
                         "ucinewgame", "position startpos", "go nodes 65",
                         "position fen 7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", "go nodes 64"])
    if ("uciok" not in stdout or "readyok" not in stdout or
            not trace[0].endswith("e2e4 39 7 6501") or not trace[1].endswith(" 128") or
            stdout[-1] != "bestmove 0000"):
        raise AssertionError(stdout)
    for name in ("suites-x1.json", "suites-heldout-x1.json.gz", "suites-stress.json.gz"):
        read = gzip.open if name.endswith(".gz") else open
        with read(RESULTS / name, "rt", encoding="utf-8") as f:
            total = sum(check_suite(suite) for suite in json.load(f))
        print(f"{name}: {total} exact iteration traces and submissions", flush=True)


if __name__ == "__main__":
    main()
