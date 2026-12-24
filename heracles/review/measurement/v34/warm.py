"""Q1/C2 observers on the same 3.3 lines. Each side sees only its own searches."""
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import subprocess as sp
import tempfile

import chess
from lab import HERE, LAB, OUT, FLAGS, book, digest, edit, guarded, source
from v34.bench import trace

N = 98304


def compile_probes(work, name):
    src = source(work)/"engine"
    probe = work/"observer.c"
    probe.write_bytes((LAB/"trials/probe.c").read_bytes())
    flags = ["gcc", "-O3", "-std=c99", "-DHERACLES_V33", *FLAGS[name], "-DRELEASE_PROBE",
             "-I", src, "-I", HERE, probe]
    sp.run([*flags, "-o", work/name], check=True)
    search = src/"search.c"
    edit(search, "/* Modes 1 and 2", '#include "observe.h"\n/* Modes 1 and 2')
    edit(probe, "search_go(&b, &lim, &res);", "search_go(&b, &lim, &res); report();")
    if name == "base":
        edit(search, "eval_position_lazy(b, alpha, beta)", "observe_q(b, alpha, beta, ply, mode)")
    else:
        edit(search, "raw_eval = static_eval;", "raw_eval = static_eval; observe_entry(b, ply);")
        update = "corr_update(b, ply, depth, best_score, raw_eval);"
        edit(search, update, "observe_update(b, ply, depth, best_score, raw_eval, static_eval, flag);\n"+update)
    sp.run([*flags, "-DSB_CHECK_PKEY", "-o", work/(name+"-observed")], check=True)


def play(exe, fen):
    board = chess.Board(fen)
    moves, refs = [], [[], []]
    with ExitStack() as stack:
        players = [stack.enter_context(sp.Popen(["stdbuf", "-oL", exe, str(N)], text=True,
                                                 stdin=sp.PIPE, stdout=sp.PIPE)) for _ in range(2)]
        for e in players:
            e.stdin.write("!"+fen+"\n")
        while len(moves) < 12 and not board.is_game_over():
            j = len(moves) % 2
            players[j].stdin.write("?\n")
            players[j].stdin.flush()
            row = players[j].stdout.readline().strip()
            mv = row.split()[-4]
            refs[j].append(row)
            board.push_uci(mv)
            moves.append(mv)
            for e in players:
                e.stdin.write("+"+mv+"\n")
    assert all(e.returncode == 0 for e in players)
    return moves, refs


def replay(exe, lines, expected):
    p = sp.run([exe, str(N)], text=True, input="\n".join(lines)+"\n", capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr)
    assert p.stdout.splitlines() == expected
    stats = [list(map(int, line.split())) for line in p.stderr.splitlines()]
    assert len(stats) == len(expected)
    return stats


def main():
    guarded()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        work = Path(tmp)
        for name in ("base", "full"):
            compile_probes(work, name)
        results = []
        for i, fen in enumerate(book(18000, 18064), 18000):
            moves, refs = play(work/"base", fen)
            record = dict(line=i, moves=moves, players=[])
            for side in (0, 1):
                lines = ["!"+fen]
                for j, mv in enumerate(moves):
                    if j % 2 == side:
                        lines.append("?")
                    lines.append("+"+mv)
                expected = trace(work/"full", N, lines)
                q = replay(work/"base-observed", lines, refs[side])
                c = replay(work/"full-observed", lines, expected)
                record["players"].append(dict(q=q, c=c, base=refs[side], full=expected))
            results.append(record)
            if i % 16 == 15:
                print("openings", len(results), flush=True)
        out = OUT/"warm.json.gz"
        raw = json.dumps(results, separators=(",", ":")).encode()
        out.write_bytes(gzip.compress(raw, mtime=0))
        print(out, digest(out), flush=True)


if __name__ == "__main__":
    main()
