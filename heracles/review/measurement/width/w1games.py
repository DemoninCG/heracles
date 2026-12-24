"""W1 games (plan.md): every arm against the H48 control at fixed node counts, and the analysis.

A pair is one opening line played with both colours, arm against control. On
line i the arm uses seed 1 + (i mod 2) and the control 1 + (floor(i/2) mod 2).
Both seats run with the design's switches (ALPHARED1, CORR, CONTH, SE) and the
same calibration level (raw or k90t8 head files from w1build.py).

Game rules, book and pentanomial interval come from the frozen snapshot
(tune/x01 5eca709 + switchboard-f2.patch), not from any live worktree. The play
loop is method/factorial.py's, copied so it binds to the snapshot's rules.

Use (under ../throughput/mguard.py 1200):
  python -B w1games.py run DESIGN.json OUT.jsonl
  python -B w1games.py analyze DESIGN.json OUT.jsonl [RESULT.json]
"""
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

import numpy as np

SNAP_TUNE = Path("/home/corban/heracles-tune-data/width/src/f2/heracles/tune")
BOOK_SHA = "56324c2ea3343753801a9c310486d5cb4f4e18cf2412a858b4010b757e7031bf"
sys.path.insert(0, str(SNAP_TUNE))
import chess  # noqa: E402
import match  # noqa: E402  (snapshot rules: Syzygy, resign, draw, cap)
import sprt  # noqa: E402  (snapshot elo_ci)

assert Path(match.__file__).resolve().parent == SNAP_TUNE.resolve()
SW = {"ALPHARED1": 0x4, "CORR": 0x20, "CONTH": 0x40, "SE": 0x80}
CONTROL = "C48"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def seeds(line):
    return 1 + line % 2, 1 + (line//2) % 2


def book(lo, hi):
    assert sha(match.BOOK) == BOOK_SHA
    lines = [s for s in match.BOOK.read_text().split("\n") if s]
    assert len(lines) == 34700
    return lines[lo:hi]


def defaults():
    text = (SNAP_TUNE.parent/"engine/tune_params.h").read_text()
    return {m[0]: int(m[1]) for m in re.findall(r"TP\((\w+),\s*(-?\d+)\)", text)}


class Seat:
    """One engine process, reset and verified before every game."""

    def __init__(self, exe):
        self.p = sp.Popen([exe], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True, bufsize=1)
        self.send("uci")
        self.until("uciok")
        self.head = None
        self.bits = None

    def send(self, s):
        self.p.stdin.write(s+"\n")
        self.p.stdin.flush()

    def until(self, token):
        out = []
        for line in self.p.stdout:
            line = line.rstrip("\n")
            out.append(line)
            if line.startswith(token):
                return out
        raise RuntimeError(f"engine exited waiting for {token}")

    def prepare(self, bits, head, checksum, tp):
        if self.bits != bits:
            for k, v in SW.items():
                self.send(f"setoption name SW_{k} value {int(bool(bits & v))}")
            self.bits = bits
        if self.head != head:
            self.send(f"setoption name HeadFile value {head}")
            self.head = head
        self.send("ucinewgame")
        self.send("swinfo")
        self.send("isready")
        lines = self.until("readyok")[:-1]
        assert not [x for x in lines if "error" in x or "unknown" in x], lines
        got = re.search(r"sw ([0-9a-f]{8}) head ([0-9a-f]{8})(.*)", lines[-1])
        assert int(got[1], 16) == bits and got[2] == checksum, (got[1], got[2], checksum)
        assert {k: int(v) for k, v in (t.split("=") for t in got[3].split())} == tp, "tune values differ"

    def go(self, fen, moves, nodes):
        self.send(f"position fen {fen}"+(" moves "+" ".join(moves) if moves else ""))
        self.send(f"go nodes {nodes}")
        lines = self.until("bestmove")
        score = None
        for line in lines[:-1]:
            t = line.split()
            if t[:2] == ["info", "depth"] and "score" in t:
                i = t.index("score")
                score = int(t[i+2]) if t[i+1] == "cp" else (30000 if int(t[i+2]) > 0 else -30000)
        return lines[-1].split()[1], score


def play(white, black, fen, wn, bn):
    """method/factorial.py play(): tune/match.py's rules with a node count per side."""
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


_D, _SEATS, _TP = None, {}, None


def _worker_init(design, cpus):
    global _D, _SEATS, _TP
    if cpus:
        ident = mp.current_process()._identity
        os.sched_setaffinity(0, {cpus[(ident[0]-1) % len(cpus)]})
    _D, _SEATS, _TP = design, {}, defaults()


def _seat(arm, seed):
    key = (arm, seed)
    if key not in _SEATS:
        _SEATS[key] = Seat(_D["engines"][arm][str(seed)]["exe"])
    return _SEATS[key]


def pair_job(job):
    line, fen, arm, cal = job
    a, c = seeds(line)
    ea, ec = _D["engines"][arm][str(a)], _D["engines"][CONTROL][str(c)]
    A, C = _seat(arm, a), _seat(CONTROL, c)
    bits = sum(SW[s] for s in _D["switches"])
    n = _D["nodes"]
    out = []
    for g, (w, b) in enumerate(((A, C), (C, A))):
        A.prepare(bits, ea["heads"][cal], ea["head_sums"][cal], _TP)
        C.prepare(bits, ec["heads"][cal], ec["head_sums"][cal], _TP)
        t0 = time.monotonic()
        r, plies, reason = play(w, b, fen, n, n)
        out.append([line, arm, cal, g, r if g == 0 else 1.-r, plies, reason, a, c,
                    round(time.monotonic()-t0, 3)])
    return out


def load(path):
    by = {}
    if path.exists():
        for s in path.read_text().splitlines():
            if s.strip():
                r = json.loads(s)
                by.setdefault((r[0], r[1], r[2]), []).append(r)
    return {k: sorted(v, key=lambda r: r[3]) for k, v in by.items() if len(v) == 2}


def verify_design(design):
    for arm, per in design["engines"].items():
        for seed, e in per.items():
            assert sha(e["exe"]) == e["exe_sha256"], (arm, seed, "binary changed")
            for cal, h in e["heads"].items():
                assert sha(h) == e["head_sha256"][cal], (arm, seed, cal, "head changed")


def run(design_path, dest):
    design = json.loads(design_path.read_text())
    verify_design(design)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"throughput"))
    from mguard import inside
    inside()
    monitor = os.getppid()
    done = load(dest)
    dest.write_text("".join(json.dumps(r)+"\n" for k in sorted(done) for r in done[k]))
    lo, hi = design["lines"]
    fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(line, fens[line], arm, cal) for line in range(lo, hi)
            for arm in design["arms"] for cal in design["calibrations"] if (line, arm, cal) not in done]
    cpus = [int(c) for c in design.get("cpus", "").split(",") if c != ""]
    if todo:   # G3: the first job, played twice in fresh processes, must agree exactly
        with mp.Pool(2, _worker_init, (design, cpus[:2])) as pool:
            x, y = pool.map(pair_job, [todo[0], todo[0]])
        assert [r[:9] for r in x] == [r[:9] for r in y], (x, y)
    print(f"{design['name']}: {len(todo)} pairs to play ({len(done)} done); determinism check passed", flush=True)
    tic, n = time.monotonic(), 0
    with mp.Pool(design["workers"], _worker_init, (design, cpus)) as pool, dest.open("a", buffering=1) as out:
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


# ---------------------------------------------------------------- analysis
PENTA = (0, .25, .5, .75, 1)


def elo_from_scores(s):
    """sprt.elo_ci's normal interval, applied to per-line mean scores."""
    s = np.asarray(s, float)
    m, se = s.mean(), s.std()/math.sqrt(len(s))
    f = lambda v: -400*math.log10(1/min(max(v, 1e-6), 1-1e-6)-1)
    e, lo, hi = f(m), f(m-1.96*se), f(m+1.96*se)
    return dict(elo=round(e, 2), ci95=[round(lo, 2), round(hi, 2)], se=round((hi-lo)/3.92, 2),
                score=round(m, 4), lines=len(s))


def analyze(design_path, path, dest=None):
    design = json.loads(design_path.read_text())
    pairs = load(path)
    prices = design["prices"]
    out = dict(name=design["name"], nodes=design["nodes"], lines=design["lines"], arms={})
    games = [r for v in pairs.values() for r in v]
    out["games"] = len(games)
    out["draws"] = round(sum(r[4] == .5 for r in games)/max(1, len(games)), 3)
    out["mean_plies"] = round(sum(r[5] for r in games)/max(1, len(games)), 1)
    reasons = {}
    for r in games:
        reasons[r[6]] = reasons.get(r[6], 0)+1
    out["reasons"] = reasons
    lines = sorted({k[0] for k in pairs})
    score = {}   # (arm, cal) -> {line: pair score}
    for (line, arm, cal), v in pairs.items():
        score.setdefault((arm, cal), {})[line] = (v[0][4]+v[1][4])/2
    for arm in design["arms"]:
        res = dict(price=prices[arm], by_calibration={}, by_seeds={})
        for cal in design["calibrations"]:
            d = score.get((arm, cal), {})
            if not d:
                continue
            penta = [sum(1 for s in d.values() if s == p) for p in PENTA]
            e, lo, hi, m = sprt.elo_ci(penta)
            res["by_calibration"][cal] = dict(pairs=len(d), penta=penta, elo=round(e, 2),
                                              ci95=[round(lo, 2), round(hi, 2)], score=round(m, 4))
        common = [ln for ln in lines if all(ln in score.get((arm, c), {}) for c in design["calibrations"])]
        if common:
            per_line = [np.mean([score[(arm, c)][ln] for c in design["calibrations"]]) for ln in common]
            res["pooled"] = elo_from_scores(per_line)
            for a in (1, 2):
                for c in (1, 2):
                    sel = [np.mean([score[(arm, k)][ln] for k in design["calibrations"]])
                           for ln in common if seeds(ln) == (a, c)]
                    if sel:
                        res["by_seeds"][f"arm s{a} v control s{c}"] = elo_from_scores(sel)
            E, SE = res["pooled"]["elo"], res["pooled"]["se"]
            P = prices[arm]
            if design["stage"] == "screen":
                res["projected_98k"] = round(0.8*E, 2)
                res["advance"] = bool(0.8*(E+1.96*SE) > P)
                res["rank_value"] = round(0.8*E-P, 2)
            else:
                lo95, hi95 = res["pooled"]["ci95"]
                res["verdict"] = "pays" if lo95 > P else "does not pay" if hi95 < P else "unresolved"
                res["net_value"] = round(E-P, 2)
        out["arms"][arm] = res
    if design["stage"] == "screen":
        adv = sorted([a for a in design["arms"] if out["arms"].get(a, {}).get("advance")],
                     key=lambda a: -out["arms"][a]["rank_value"])
        out["advance"] = adv[:2]
        if "W64" in design["arms"] and "W64q" in design["arms"]:
            out["precision_penalty"] = penalty(score, design, "W64q", "W64")
    if dest:
        Path(dest).write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=1))
    return out


def penalty(score, design, a, b, reps=10000):
    """Paired difference of pooled Elo, a - b, with a bootstrap over lines."""
    cals = design["calibrations"]
    common = sorted(set.intersection(*[set(score.get((x, c), {})) for x in (a, b) for c in cals]))
    sa = np.array([np.mean([score[(a, c)][ln] for c in cals]) for ln in common])
    sb = np.array([np.mean([score[(b, c)][ln] for c in cals]) for ln in common])
    f = lambda m: -400*np.log10(1/np.clip(m, 1e-6, 1-1e-6)-1)
    rng = np.random.default_rng(20261220)
    idx = rng.integers(0, len(common), (reps, len(common)))
    boot = f(sa[idx].mean(1))-f(sb[idx].mean(1))
    lo, hi = np.percentile(boot, [2.5, 97.5])
    d = float(f(sa.mean())-f(sb.mean()))
    verdict = "viable" if lo > -10 else "not viable" if hi < -10 else "unresolved"
    return dict(arms=[a, b], lines=len(common), delta=round(d, 2), ci95=[round(float(lo), 2), round(float(hi), 2)],
                se=round(float(boot.std()), 2), verdict=verdict)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif len(sys.argv) >= 4 and sys.argv[1] == "analyze":
        analyze(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        raise SystemExit(__doc__)
