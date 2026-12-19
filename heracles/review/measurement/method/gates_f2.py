"""Gates for the F2 ports (QSMC, CORR, CONTH, SE, R50, HIND, THREAT) in the switchboard.

The ported ideas have no exact reference: the review/search-ideas originals
ran on an older engine. What can be checked is checked here:

S0  builds without -DHERACLES_SWITCHBOARD (heracles_uci, heracles_tune, the four
    -DRC_* builds) are byte-identical to the same builds of tune/x01
S1  each new switch, alone, changes at least one search and every bestmove is
    legal (160 positions at 16,384 nodes and 40 at 100,000, as gates.py)
S2  all eleven search switches together: every bestmove legal
S3  with all eleven on, two games played twice through ucinewgame are identical
    (the full reset also clears the new tables)

gates.py (G0-G4) is rerun separately on the same binary.
Use: python -B ../../recursive/caller/guard.py gates_f2.py gates_f2.json   (or under mguard)
"""
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

import chess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import BOOK, ENGINE_DIR, SWITCH, UCI, book, digest, guarded  # noqa: E402
from gates import SRCS, build, positions, sequence  # noqa: E402

NEW = ("QSMC", "CORR", "CONTH", "SE", "R50", "HIND", "THREAT")
ALL = ("SPC", "LMRDS", "ALPHARED1", "DRAW") + NEW


def legal(pos, res):
    bad = 0
    for p, (_, mv) in zip(pos+pos[::4], res):
        t = p.split()
        b = chess.Board(" ".join(t[2:8])) if t[1] == "fen" else chess.Board()
        if "moves" in t:
            for m in t[t.index("moves")+1:]:
                b.push_uci(m)
        bad += chess.Move.from_uci(mv) not in b.legal_moves
    return bad


def identical_builds(tmp):
    """S0: compare non-switchboard builds of this worktree and of tune/x01."""
    base = tmp/"tune-x01"
    base.mkdir()
    for name in SRCS+[p.name for p in ENGINE_DIR.glob("*.h")]:
        text = sp.run(["git", "-C", str(ENGINE_DIR), "show", f"tune/x01:heracles/engine/{name}"],
                      capture_output=True, check=True).stdout
        (base/name).write_bytes(text)
    here = tmp/"method"
    shutil.copytree(ENGINE_DIR, here, ignore=shutil.ignore_patterns("*.o", "heracles_*"))
    out = {}
    for tag, defs in (("heracles_uci", []), ("heracles_tune", ["-DHERACLES_TUNE"]),
                      *[(f"rc_{s}", [f"-DRC_{s}"]) for s in ("SPC", "LMRDS", "ALPHARED1", "DRAW")]):
        a = build(base, tmp/f"{tag}.base", *defs)
        b = build(here, tmp/f"{tag}.new", *defs)
        out[tag] = a.read_bytes() == b.read_bytes()
        print(f"S0 {tag}: {'identical' if out[tag] else 'DIFFERS'}", flush=True)
    return out


def games_twice(opts):
    """S3: two 16k games from book lines 24100-24101, each played twice after ucinewgame."""
    fens = book(24100, 24102)
    pair = [UCI(SWITCH), UCI(SWITCH)]
    for e in pair:
        for c in opts:
            e.send(c)
    runs = []
    for _ in range(2):
        for fen in fens:
            for e in pair:
                e.send("ucinewgame")
                e.ready()
            b, moves = chess.Board(fen), []
            while not b.is_game_over(claim_draw=True) and len(moves) < 160:
                eng = pair[0] if b.turn == chess.WHITE else pair[1]
                _, mv = eng.search(f"position fen {fen}"+(" moves "+" ".join(moves) if moves else ""), 16384)
                b.push_uci(mv)
                moves.append(mv)
            runs.append(moves)
    for e in pair:
        e.close()
    return runs[:2] == runs[2:], sum(len(r) for r in runs[:2])


def main(dest):
    assert not dest.exists()
    guard = guarded()
    tic = time.monotonic()
    pos = positions()
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        results["S0"] = identical_builds(Path(tmp))
    off = sequence(SWITCH, [], pos)
    assert legal(pos, off[1]) == 0
    results["S1"] = {}
    for s in NEW:
        on = sequence(SWITCH, [f"setoption name SW_{s} value 1"], pos)
        diff = sum(a != b for a, b in zip(off[1], on[1]))
        bad = legal(pos, on[1])
        errors = [x for x in on[0] if "error" in x or "unknown" in x]
        results["S1"][s] = dict(changed_searches=diff, illegal=bad, errors=errors)
        print(f"S1 {s}: changed {diff}/{len(on[1])} searches, illegal {bad}", flush=True)
    opts = [f"setoption name SW_{s} value 1" for s in ALL]
    every = sequence(SWITCH, opts, pos)
    results["S2"] = dict(illegal=legal(pos, every[1]),
                         changed_searches=sum(a != b for a, b in zip(off[1], every[1])))
    print(f"S2 all eleven: illegal {results['S2']['illegal']}, changed {results['S2']['changed_searches']}", flush=True)
    same, plies = games_twice(opts)
    results["S3"] = dict(identical=same, plies=plies)
    print(f"S3 determinism with all eleven on: {'identical' if same else 'DIFFERS'} ({plies} plies)", flush=True)
    passed = (all(results["S0"].values())
              and all(v["changed_searches"] > 0 and v["illegal"] == 0 and not v["errors"]
                      for v in results["S1"].values())
              and results["S2"]["illegal"] == 0 and same)
    dest.write_text(json.dumps(dict(passed=passed, guard=guard, switch_sha256=digest(SWITCH),
                                    book_sha256=digest(BOOK), seconds=round(time.monotonic()-tic),
                                    results=results), indent=1)+"\n")
    print("F2 GATES PASSED" if passed else "F2 GATES FAILED", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
