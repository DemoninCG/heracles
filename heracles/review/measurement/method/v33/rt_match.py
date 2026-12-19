"""Real-time 68000 games on Max Plus: two Mac disks at cyclic 40 moves in 2 hours.

Clock and limits are trials/pairs.py's (period 432,000 ticks at 60 Hz; soft/hard
from the remaining time; debit measured on the Mac's own Ticks including
dispatch; a fall to zero loses). Each leg boots both guests fresh (JIT, clock
scale 0.95), checks the 2 MB TT, sets the start FEN and plays without book
(time search, max_nodes 0). Termination: python-chess outcome with draw
claims, or 400 plies. No score adjudication.

Openings: 8moves_v3 lines [lo, hi), each played twice with colours reversed.

Use (P12, under ../../throughput/mguard.py):
  python -B rt_match.py run NAME DISK_A DISK_B LO HI OUT.jsonl [ELO0 ELO1]
  python -B rt_match.py score OUT.jsonl
With ELO0 ELO1 the match stops when the tuning agent's pentanomial SPRT
(alpha = beta = 0.05) decides on the longest complete prefix of lines,
checked every 25 finished pairs; HI - LO is the cap. A rerun resumes.
"""
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

import chess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, "/home/corban/heracles/heracles/trials")
sys.path.insert(0, "/home/corban/heracles/heracles/match")
from common import book, digest, guarded  # noqa: E402
from pairs import PERIOD, debit, limits  # noqa: E402  (trials/pairs.py: the D-series cyclic clock)
from mac_driver import HeraclesMacWorker  # noqa: E402


class Guest:
    def __init__(self, disk):
        self.disk = disk

    def start(self, fen):
        self.mac = HeraclesMacWorker(str(self.disk), core="jit")
        assert self.mac.tt_bytes == 2097152, self.mac.tt_bytes
        self.mac.reset_snapshot()
        self.mac.new_game()
        self.mac.set_fen(fen)

    def clock(self):
        return int.from_bytes(self.mac._peek_bytes(0x16A, 4), "big")   # low-memory Ticks

    def search(self, rem, done):
        soft, hard = limits(rem, done)
        before = self.clock()
        r = self.mac.search(soft, hard, max_nodes=0)
        used = (self.clock() - before) & 0xffffffff
        if used < r["ticks"] or not r["nodes"]:
            raise RuntimeError(("clock or book", used, r))
        return dict(move=r["move"], nodes=r["nodes"], depth=r["depth"], ticks=r["ticks"], debit=used)

    def play(self, uci):
        self.mac.play_move(uci)

    def close(self):
        self.mac.close()


def game(fen, disks, a_white):
    """One game; returns the score of engine A (disks[0])."""
    guests = [Guest(disks[0]), Guest(disks[1])]
    white, black = (guests[0], guests[1]) if a_white else (guests[1], guests[0])
    board = chess.Board(fen)
    for g in guests:
        g.start(fen)
    clocks = {chess.WHITE: PERIOD, chess.BLACK: PERIOD}
    # The start position's moves count toward the first 40-move period, as the
    # anchor harness counts its opening moves (8moves_v3: 8 moves each side).
    done = {chess.WHITE: board.fullmove_number - 1 + (board.turn == chess.BLACK),
            chess.BLACK: board.fullmove_number - 1}
    nodes = {chess.WHITE: 0, chess.BLACK: 0}
    plies = 0
    try:
        while True:
            out = board.outcome(claim_draw=True)
            if out:
                w = 0.5 if out.winner is None else (1.0 if out.winner == chess.WHITE else 0.0)
                end = out.termination.name
                break
            if plies >= 400:
                w, end = 0.5, "CAP"
                break
            side = board.turn
            eng = white if side == chess.WHITE else black
            r = eng.search(clocks[side], done[side])
            clocks[side] = debit(clocks[side], done[side], r["debit"], PERIOD)
            done[side] += 1
            nodes[side] += r["nodes"]
            if not clocks[side]:
                w, end = (0.0 if side == chess.WHITE else 1.0), "FLAG"
                break
            move = chess.Move.from_uci(r["move"])
            if move not in board.legal_moves:
                w, end = (0.0 if side == chess.WHITE else 1.0), "ILLEGAL"
                break
            board.push(move)
            plies += 1
            for g in guests:
                g.play(r["move"])
    finally:
        for g in guests:
            g.close()
    a = w if a_white else 1.0 - w
    a_side, b_side = (chess.WHITE, chess.BLACK) if a_white else (chess.BLACK, chess.WHITE)
    return dict(a_white=a_white, a_score=a, end=end, plies=plies,
                a_nodes=nodes[a_side], b_nodes=nodes[b_side])


def pair(task):
    line, fen, disks = task
    t0 = time.monotonic()
    games = [game(fen, disks, True), game(fen, disks, False)]
    return dict(line=line, games=games, y=sum(g["a_score"] for g in games)/2,
                seconds=round(time.monotonic()-t0, 1))


def score(path):
    rows = [r for _, r in sorted(rows_of(path).items())]
    ys = [r["y"] for r in rows]
    n = len(ys)
    m = sum(ys)/n
    sd = math.sqrt(sum((y-m)**2 for y in ys)/(n-1)) if n > 1 else float("nan")
    se = sd/math.sqrt(n)
    elo = lambda p: -400*math.log10(1/min(max(p, 1e-6), 1-1e-6)-1)
    penta = [sum(abs(y-k/4) < 1e-9 for y in ys) for k in range(5)]
    games = [g for r in rows for g in r["games"]]
    ends = {}
    for g in games:
        ends[g["end"]] = ends.get(g["end"], 0)+1
    nps = sum(g["a_nodes"] for g in games)/max(1, sum(g["b_nodes"] for g in games))
    out = dict(pairs=n, penta=penta, score=round(m, 4), elo=round(elo(m), 1),
               ci95=[round(elo(m-1.96*se), 1), round(elo(m+1.96*se), 1)], ends=ends,
               mean_plies=round(sum(g["plies"] for g in games)/len(games), 1),
               node_ratio_a_over_b=round(nps, 3))
    print(json.dumps(out))
    return out


def rows_of(path):
    """Finished pairs by line; tolerates a last line cut by a stop."""
    out = {}
    for s in Path(path).read_text().splitlines():
        try:
            r = json.loads(s)
        except ValueError:
            continue
        if "line" in r:
            out[r["line"]] = r
    return out


def sprt_state(rows, lo, hi, elo0, elo1):
    """The tuning agent's pentanomial SPRT (tune/sprt.py), alpha = beta = 0.05, on
    the longest complete prefix of lines, so the stopping point is reproducible."""
    sys.path.insert(0, "/home/corban/heracles-method/heracles/tune")
    import sprt
    penta, n, llr = [0]*5, 0, 0.0
    for line in range(lo, hi):
        if line not in rows:
            break
        penta[int(round(rows[line]["y"]*4))] += 1
        n += 1
        llr = sprt.llr(penta, elo0, elo1)
        if llr >= math.log(0.95/0.05):
            return dict(pairs=n, penta=penta, llr=round(llr, 3), verdict="H1")
        if llr <= math.log(0.05/0.95):
            return dict(pairs=n, penta=penta, llr=round(llr, 3), verdict="H0")
    verdict = "cap" if n >= hi-lo else None
    return dict(pairs=n, penta=penta, llr=round(llr, 3), verdict=verdict)


def run(name, disk_a, disk_b, lo, hi, dest, elo0=None, elo1=None):
    dest = Path(dest)
    guarded()
    monitor = os.getppid()
    disks = (Path(disk_a), Path(disk_b))
    sequential = elo0 is not None
    if dest.exists():
        rows = rows_of(dest)
        dest.write_text(dest.read_text().split("\n", 1)[0]+"\n"
                        + "".join(json.dumps(rows[k])+"\n" for k in sorted(rows)))
    else:
        rows = {}
        dest.write_text(json.dumps(dict(name=name, disks=[str(d) for d in disks],
                                        sha256=[digest(d) for d in disks], lines=[lo, hi],
                                        period=PERIOD, sprt=[elo0, elo1] if sequential else None))+"\n")
    if sequential and sprt_state(rows, lo, hi, elo0, elo1)["verdict"]:
        print(name, "already decided", sprt_state(rows, lo, hi, elo0, elo1), flush=True)
        return
    fens = dict(zip(range(lo, hi), book(lo, hi)))
    # In line order, so the complete prefix grows steadily for the sequential test.
    todo = [(line, fens[line], disks) for line in range(lo, hi) if line not in rows]
    tic, n = time.monotonic(), 0
    with mp.Pool(12) as pool, dest.open("a", buffering=1) as out:
        for row in pool.imap_unordered(pair, todo):
            out.write(json.dumps(row)+"\n")
            rows[row["line"]] = row
            n += 1
            if n % 25 == 0:
                st = sprt_state(rows, lo, hi, elo0, elo1) if sequential else None
                print(f"{name}: {n}/{len(todo)} new pairs, {time.monotonic()-tic:.0f} s"
                      + (f", prefix SPRT {st}" if st else ""), flush=True)
                if st and st["verdict"]:
                    pool.terminate()
                    break
            if os.getppid() != monitor:
                pool.terminate()
                raise SystemExit("guard monitor exited")
    if sequential:
        st = sprt_state(rows_of(dest), lo, hi, elo0, elo1)
        with dest.open("a") as out:
            out.write(json.dumps(dict(decision=st))+"\n")
        print(f"{name}: decision {st}", flush=True)
    print(f"{name}: finished {n} new pairs in {time.monotonic()-tic:.0f} s", flush=True)
    score(dest)


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        bounds = [float(x) for x in sys.argv[8:10]] if len(sys.argv) >= 10 else [None, None]
        run(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]), sys.argv[7], *bounds)
    elif sys.argv[1:2] == ["score"]:
        score(sys.argv[2])
    else:
        raise SystemExit(__doc__)
