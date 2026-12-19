"""Mirror factorial games with the switchboard engine, and their analysis.

Each opening line plays one setting of every switch (a row x of +-1 values)
against its exact opposite (-x), once with each colour. Rows come from
16-run orthogonal arrays: every block of 16 consecutive lines uses k random
distinct non-constant columns of the 16x16 Sylvester Hadamard matrix with
random signs and row order (seeded by the design). Within a block every pair of
switches is balanced and orthogonal; across blocks the matchups vary.

Factors: NODES (on = n*2^(1/4) search counts, off = n*2^(-1/4); their ratio
is sqrt 2), G8 / K90T8 (output heads; K90T8 is applied on top of G8 when both
are on), THETA (SPSA theta5000 constants) and the runtime switches SPC,
LMRDS, ALPHARED1, DRAW. "Off" is X01 for everything but NODES.

Game rules are the tuning harness's (tune/match.py): Syzygy WDL <= 5 pieces,
resign after 3 moves each at +-1000 cp agreed, draw after 12 plies within
+-8 cp past ply 80, 400-ply cap. ucinewgame fully resets the switchboard
engine, so each game depends only on its opening and the two settings.

Use (under ../throughput/mguard.py, P12):
  python -B factorial.py run DESIGN.json OUT.jsonl
  python -B factorial.py analyze DESIGN.json OUT.jsonl [RESULT.json]
"""
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import re
import sys
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"throughput"))
from common import (SW_BITS, SWITCHES, TUNE_DIR, UCI, book, digest, heads,  # noqa: E402
                    theta, tune_defaults, write_head)

sys.path.insert(0, str(TUNE_DIR))
import chess  # noqa: E402
import match  # noqa: E402  (adjudication constants and the Syzygy handle)

KNOWN = ("NODES", "G8", "K90T8", "THETA", *SWITCHES)
ELO = 400/math.log(10)   # natural-logit units -> Elo


def hadamard16():
    i = np.arange(16)
    return np.array([[(-1) ** bin(a & b).count("1") for b in i] for a in i])


def rows(design):
    """{line: row} for the design's lines; rows are +-1 int vectors over factors."""
    lo, hi = design["lines"]
    k = len(design["factors"])
    H = hadamard16()
    out = {}
    for start in range(lo, hi, 16):
        rng = np.random.default_rng([design["seed"], start])
        cols = rng.choice(np.arange(1, 16), size=k, replace=False)
        signs = rng.choice([-1, 1], size=k)
        order = rng.permutation(16)
        block = H[order][:, cols]*signs
        for j, line in enumerate(range(start, min(start+16, hi))):
            out[line] = [int(v) for v in block[j]]
    return out


def setting(design, x):
    """Engine setting for row x: nodes, head name, tune values, switch bits."""
    f = dict(zip(design["factors"], x))
    n = design["nodes"]
    nodes = int(round(n*2**(f.get("NODES", -1)/4))) if "NODES" in f else n
    head = ("G8" if f.get("G8", -1) > 0 else "X") + ("K90T8" if f.get("K90T8", -1) > 0 else "")
    head = {"XK90T8": "K90T8", "G8K90T8": "G8K90T8"}.get(head, head)
    tp = theta() if f.get("THETA", -1) > 0 else tune_defaults()
    bits = sum(SW_BITS[s] for s in SWITCHES if f.get(s, -1) > 0)
    return dict(nodes=nodes, head=head, tp=tp, bits=bits, switches=[s for s in SWITCHES if s in f])


class Seat(UCI):
    """A switchboard engine that is reconfigured, reset and verified per game."""

    def __init__(self, exe, files, sums):
        super().__init__(exe)
        self.files, self.sums, self.now = files, sums, {}

    def prepare(self, s):
        want = {**{f"SW_{k}": int(bool(s["bits"] & SW_BITS[k])) for k in s["switches"]}, **s["tp"]}
        for k, v in want.items():
            if self.now.get(k) != v:
                self.send(f"setoption name {k} value {v}")
                self.now[k] = v
        if self.now.get("head") != s["head"]:
            self.send(f"setoption name HeadFile value {self.files[s['head']]}")
            self.now["head"] = s["head"]
        self.send("ucinewgame")
        self.send("swinfo")
        lines = self.ready()
        assert not [x for x in lines if "error" in x or "unknown" in x], lines
        got = re.search(r"sw ([0-9a-f]{8}) head ([0-9a-f]{8})(.*)", lines[-1])
        tp = dict(t.split("=") for t in got[3].split())
        assert int(got[1], 16) == s["bits"], (got[1], s["bits"])
        assert got[2] == self.sums[s["head"]], (got[2], s["head"])
        assert {k: int(v) for k, v in tp.items()} == s["tp"], "tune values differ"

    def go(self, fen, moves, nodes):
        info, mv = self.search(f"position fen {fen}"+(" moves "+" ".join(moves) if moves else ""), nodes)
        score = None
        for line in info:
            t = line.split()
            if t[:2] == ["info", "depth"] and "score" in t:
                i = t.index("score")
                score = int(t[i+2]) if t[i+1] == "cp" else (30000 if int(t[i+2]) > 0 else -30000)
        return mv, score


def play(white, black, fen, wn, bn):
    """tune/match.py's rules with a node count per side. Returns (score for white, plies, reason)."""
    board = chess.Board(fen)
    moves, plies, drawn = [], 0, 0
    lost = {chess.WHITE: 0, chess.BLACK: 0}
    won = {chess.WHITE: 0, chess.BLACK: 0}
    tb = match.tablebase()
    while True:
        if board.is_checkmate():
            return (0. if board.turn == chess.WHITE else 1.), plies, "mate"
        if board.is_stalemate() or board.is_insufficient_material():
            return .5, plies, "draw-rule"
        if board.halfmove_clock >= 100 or board.is_repetition(3):
            return .5, plies, "draw-claim"
        if tb is not None and chess.popcount(board.occupied) <= 5 and not board.castling_rights:
            try:
                wdl = tb.probe_wdl(board)
            except (KeyError, chess.syzygy.MissingTableError):
                wdl = None
            if wdl is not None:
                if abs(wdl) < 2:
                    return .5, plies, "tb"
                return (1. if (wdl > 0) == (board.turn == chess.WHITE) else 0.), plies, "tb"
        if plies >= match.MAX_PLIES:
            return .5, plies, "cap"
        side = board.turn
        eng, n = (white, wn) if side == chess.WHITE else (black, bn)
        mv, sc = eng.go(fen, moves, n)
        move = chess.Move.from_uci(mv)
        if move not in board.legal_moves:
            raise RuntimeError(f"illegal move {mv} in {board.fen()}")
        sc = 0 if sc is None else sc
        lost[side] = lost[side]+1 if sc <= -match.RESIGN else 0
        won[side] = won[side]+1 if sc >= match.RESIGN else 0
        drawn = drawn+1 if abs(sc) <= match.DRAW_CP else 0
        board.push(move)
        moves.append(mv)
        plies += 1
        need = match.RESIGN_PLIES//2
        if lost[side] >= need and won[not side] >= need:
            return (0. if side == chess.WHITE else 1.), plies, "resign"
        if won[side] >= need and lost[not side] >= need:
            return (1. if side == chess.WHITE else 0.), plies, "resign"
        if plies >= match.DRAW_AFTER and drawn >= match.DRAW_PLIES:
            return .5, plies, "adj-draw"


_seats = None


def _worker_init(exe, cpus, files, sums):
    global _seats
    if cpus:
        ident = mp.current_process()._identity
        os.sched_setaffinity(0, {cpus[(ident[0]-1) % len(cpus)]})
    _seats = (Seat(exe, files, sums), Seat(exe, files, sums))


def pair_job(args):
    """Both colours of one opening line: c = setting(x) against cbar = setting(-x)."""
    design, line, fen, x = args
    c, cbar = setting(design, x), setting(design, [-v for v in x])
    out = []
    for g, (w, b) in enumerate(((c, cbar), (cbar, c))):
        _seats[0].prepare(w)
        _seats[1].prepare(b)
        t0 = time.monotonic()
        r, plies, reason = play(_seats[0], _seats[1], fen, w["nodes"], b["nodes"])
        out.append([line, x, g, r if g == 0 else 1.-r, plies, reason,
                    w["nodes"], b["nodes"], round(time.monotonic()-t0, 3)])
    return out


def prepare_heads(exe, folder):
    files, tables = {}, heads()
    for k, h in tables.items():
        files[k] = str(folder/f"{k}.txt")
        write_head(h, files[k])
    probe = UCI(exe)
    sums = {}
    for k, path in files.items():
        probe.send(f"setoption name HeadFile value {path}")
        sums[k] = re.search(r"head ([0-9a-f]{8})", probe.ready()[-1])[1]
    probe.close()
    assert len(set(sums.values())) == len(sums), sums
    return files, sums


def run(design_path, dest):
    from common import guarded
    design = json.loads(design_path.read_text())
    assert set(design["factors"]) <= set(KNOWN)
    exe = design["engine"]
    assert digest(exe) == design["engine_sha256"], "engine differs from the design's pin"
    from common import THETA
    assert digest(THETA) == design.get("theta_sha256", digest(THETA)), "theta differs from the pin"
    guarded()   # mguard (P12) or, for small jobs, the sealed single-slot guard
    monitor = os.getppid()
    done = set()
    if dest.exists():   # resume: keep complete pairs, drop a partial one
        recs = [json.loads(s) for s in dest.read_text().splitlines() if s.strip()]
        by = {}
        for r in recs:
            by.setdefault(r[0], []).append(r)
        done = {k for k, v in by.items() if len(v) == 2}
        dest.write_text("".join(json.dumps(r)+"\n" for k in sorted(done) for r in by[k]))
    lo, hi = design["lines"]
    fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(design, line, fens[line], x) for line, x in sorted(rows(design).items()) if line not in done]
    cpus = [int(c) for c in design.get("cpus", "").split(",") if c != ""]
    with tempfile.TemporaryDirectory(dir=os.environ.get("HERACLES_TMP")) as tmp:
        files, sums = prepare_heads(exe, Path(tmp))
        assert sums == design["head_checksums"], (sums, design["head_checksums"])
        # Determinism: the first job, played twice in fresh pools, must agree.
        if todo:
            with mp.Pool(2, _worker_init, (exe, cpus[:2], files, sums)) as pool:
                a, b = pool.map(pair_job, [todo[0], todo[0]])
            assert [r[:8] for r in a] == [r[:8] for r in b], (a, b)
        print(f"{design['name']}: {len(todo)} pairs to play ({len(done)} done); "
              f"determinism check passed", flush=True)
        tic, n = time.monotonic(), 0
        with mp.Pool(design["workers"], _worker_init, (exe, cpus, files, sums)) as pool, \
                dest.open("a", buffering=1) as out:
            for recs in pool.imap_unordered(pair_job, todo, chunksize=1):
                for r in recs:
                    out.write(json.dumps(r)+"\n")
                n += 1
                if n % 250 == 0:
                    print(f"{design['name']}: {n}/{len(todo)} pairs, {time.monotonic()-tic:.0f} s", flush=True)
                if os.getppid() != monitor:
                    pool.terminate()
                    raise SystemExit("guard monitor exited; stopping")
    print(f"{design['name']}: finished {n} pairs in {time.monotonic()-tic:.0f} s", flush=True)


def fit(x, y, intercept=False):
    """Quasi-binomial logistic fit of pair scores; robust (sandwich) covariance, Elo units."""
    X = np.c_[np.ones(len(x)), x] if intercept else np.asarray(x, float)
    beta = np.zeros(X.shape[1])
    for _ in range(50):
        mu = 1/(1+np.exp(-X @ beta))
        A = (X*(mu*(1-mu))[:, None]).T @ X
        step = np.linalg.solve(A, X.T @ (y-mu))
        beta += step
        if np.abs(step).max() < 1e-12:
            break
    mu = 1/(1+np.exp(-X @ beta))
    A = (X*(mu*(1-mu))[:, None]).T @ X
    B = (X*((y-mu)**2)[:, None]).T @ X
    Ai = np.linalg.inv(A)
    cov = Ai @ B @ Ai
    return beta*ELO, np.sqrt(np.diag(cov))*ELO


def analyze(design_path, path, dest=None):
    design = json.loads(design_path.read_text())
    recs = [json.loads(s) for s in path.read_text().splitlines() if s.strip()]
    by = {}
    for r in recs:
        by.setdefault(r[0], []).append(r)
    pairs = [v for v in by.values() if len(v) == 2]
    x = np.array([p[0][1] for p in pairs], float)
    y = np.array([(p[0][3]+p[1][3])/2 for p in pairs])
    est, se = fit(x, y)
    est_i, se_i = fit(x, y, intercept=True)
    k = design["factors"]
    penta = [int(np.sum(np.isclose(y, v))) for v in (0, .25, .5, .75, 1)]
    games = [r for p in pairs for r in p]
    reasons = {}
    for r in games:
        reasons[r[5]] = reasons.get(r[5], 0)+1
    effects = {f: dict(elo=round(float(e), 2), se=round(float(s), 2),
                       ci95=[round(float(e-1.96*s), 2), round(float(e+1.96*s), 2)],
                       z=round(float(e/s), 2),
                       linear=round(float(695*np.mean(x[:, j]*(y-.5))), 2))
               for j, (f, e, s) in enumerate(zip(k, est, se))}
    out = dict(name=design["name"], nodes=design["nodes"], pairs=len(pairs), penta=penta,
               draws=round(sum(r[3] == .5 for r in games)/len(games), 3),
               mean_plies=round(sum(r[4] for r in games)/len(games), 1), reasons=reasons,
               intercept=dict(elo=round(float(est_i[0]), 2), se=round(float(se_i[0]), 2)),
               effects=effects, game_seconds=round(sum(r[8] for r in games)))
    print(f"{out['name']}: {out['pairs']} pairs, draws {out['draws']}, mean plies {out['mean_plies']}, "
          f"intercept {out['intercept']['elo']:+.1f} +- {out['intercept']['se']:.1f}")
    for f, e in effects.items():
        print(f"  {f:10s} {e['elo']:+7.2f} +- {e['se']:5.2f}  [{e['ci95'][0]:+.1f}, {e['ci95'][1]:+.1f}]  "
              f"z {e['z']:+.2f}  (linear {e['linear']:+.2f})")
    if dest:
        Path(dest).write_text(json.dumps(out, indent=1)+"\n")
    return out


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif len(sys.argv) >= 4 and sys.argv[1] == "analyze":
        analyze(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        raise SystemExit(__doc__)
