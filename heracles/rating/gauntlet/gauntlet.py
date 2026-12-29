"""Heracles on the emulated Mac Plus against CCRL-listed engines at CCRL 40/15 conditions.

Heracles: cyclic 40 moves in 2 hours on the Mac's own clock (trials/pairs.py's limits and debit), no book, no pondering.
Opponents: cyclic 40 moves in 15 minutes *of an i7-4770K*, one CPU, 256 MB hash, no book, no pondering. Before every game the
worker benches Stockfish 10 on its own core, with the other games running, and scales the clock by
REF_NPS / measured nps, so heat, power profile and load do not move the opponents' strength.
Openings: 8moves_v3 (8 moves each side), every line played with both colours. Ends: python-chess rules with draw claims;
Syzygy WDL at five men; a win when both sides agree on 7 pawns for four moves each; 300 plies = draw.
Moves wait (off the clock) while the CPU is at 80 C, the project's usual ceiling.

  python gauntlet.py OUT.jsonl DISK --pairs N [--workers 6] [--engines POOL or a,b,...] [--fast SECONDS] [--first LINE]
A rerun resumes. Interrupting is safe: pairs are dealt so that every opponent has nearly equal games at any time.
"""
import argparse, json, multiprocessing as mp, os, random, re, select, subprocess, sys, time
from pathlib import Path
import chess, chess.syzygy

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["/home/corban/heracles/heracles/match", "/home/corban/heracles/heracles/trials"]
from mac_driver import HeraclesMacWorker  # noqa: E402
from pairs import PERIOD, debit, limits  # noqa: E402

BOOK = HERE / "openings.fen"              # 1,000 lines drawn at random from 8moves_v3
SF10 = os.path.expanduser("~/engines/ccrl/sf10/stockfish")
REF_NPS, REF_T = 1917886, 900.0            # Stockfish 10 bench on an i7-4770K (CCRL tester, talkchess t=79168); 40 moves in 15 min
TB = [os.path.expanduser("~/syzygy/3-4-5-wdl")]
HOT, COOL, WIN, WIN_MOVES, CAP = 80.0, 77.0, 700, 4, 300
CFG = json.loads((HERE / "engines.json").read_text())
G = {}


def temp():
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        if (h / "name").read_text().strip() == "k10temp":
            return int((h / "temp1_input").read_text()) / 1000
    return 0.0


def cool():
    t0 = time.monotonic()
    if temp() >= HOT:
        while temp() > COOL:
            time.sleep(1)
    return time.monotonic() - t0


class Uci:
    def __init__(self, name):
        e = CFG["engines"][name]
        path = f"{CFG['bin']}/{name}"
        self.p = subprocess.Popen([path], cwd=G["tmp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, bufsize=0)
        self.buf = b""
        self.say("uci")
        opts = self.until("uciok", 20)
        self.say(f"setoption name Hash value {e['hash']}")
        for o, v in (("OwnBook", "false"), ("Ponder", "false"), ("UseBook", "false"), ("Threads", "1")):
            if any(re.match(rf"option name {o} ", l) for l in opts):
                self.say(f"setoption name {o} value {v}")
        self.say("isready")
        self.until("readyok", 30)
        self.say("ucinewgame", "isready")
        self.until("readyok", 30)

    def say(self, *lines):
        self.p.stdin.write(("\n".join(lines) + "\n").encode())

    def until(self, word, limit):
        end, out = time.monotonic() + limit, []
        while True:
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                line = line.decode("latin-1").strip()
                out.append(line)
                if line.startswith(word):
                    return out
            left = end - time.monotonic()
            if left <= 0 or not select.select([self.p.stdout], [], [], left)[0]:
                raise TimeoutError(word)
            got = os.read(self.p.stdout.fileno(), 65536)
            if not got:
                raise EOFError("engine exited")
            self.buf += got

    def go(self, fen, moves, wt, bt, mtg, limit):
        self.say(f"position fen {fen}" + (" moves " + " ".join(moves) if moves else ""))
        t0 = time.monotonic()
        self.say(f"go wtime {int(wt * 1000)} btime {int(bt * 1000)} movestogo {mtg}")
        lines = self.until("bestmove", limit)
        used = time.monotonic() - t0
        score = nodes = depth = None
        for l in lines:
            m = re.search(r"score (cp|mate) (-?\d+)", l)
            if m:
                score = int(m[2]) if m[1] == "cp" else (10000 if int(m[2]) > 0 else -10000)
            m = re.search(r"\bnodes (\d+)", l)
            nodes = int(m[1]) if m else nodes
            m = re.search(r"\bdepth (\d+)", l)
            depth = int(m[1]) if m else depth
        return lines[-1].split()[1], used, score, nodes, depth

    def close(self):
        try:
            self.say("quit")
            self.p.wait(3)
        except Exception:
            self.p.kill()


def bench():
    out = subprocess.run([SF10, "bench"], capture_output=True, text=True).stderr
    return int(re.search(r"Nodes/second\s*:\s*(\d+)", out)[1])


def tb_result(board):
    if chess.popcount(board.occupied) > 5 or board.castling_rights:
        return None
    try:
        wdl = G["tb"].probe_wdl(board)
    except KeyError:
        return None
    return 0.5 if abs(wdl) < 2 else float((wdl > 0) == board.turn)


def play(name, fen, her_white):
    waited = cool()
    nps = bench()
    period = (G["fast"] or REF_T) * REF_NPS / nps
    mac = HeraclesMacWorker(G["disk"])
    mac.reset_snapshot(); mac.new_game(); mac.set_fen(fen)
    opp = Uci(name)
    board, moves, log = chess.Board(fen), [], []
    her = chess.WHITE if her_white else chess.BLACK
    h_rem, h_done = PERIOD, board.fullmove_number - 1
    o_rem, o_done = period, 0
    streak = {1: 0, -1: 0}
    t0 = time.time()
    try:
        while True:
            out = board.outcome(claim_draw=True)
            if out:
                w, end = 0.5 if out.winner is None else float(out.winner), out.termination.name
                break
            tb = tb_result(board)
            if tb is not None:
                w, end = tb, "SYZYGY"
                break
            if min(streak.values()) >= 0 and max(streak.values()) >= 2 * WIN_MOVES:
                w, end = float((streak[1] > 0) == her_white), "AGREED_WIN"
                break
            if len(moves) >= CAP:
                w, end = 0.5, "CAP"
                break
            waited += cool()
            if board.turn == her:
                before = int.from_bytes(mac._peek_bytes(0x16A, 4), "big")
                r = mac.search(*limits(h_rem, h_done), max_nodes=0)
                used = (int.from_bytes(mac._peek_bytes(0x16A, 4), "big") - before) & 0xffffffff
                h_rem = debit(h_rem, h_done, used, PERIOD)
                h_done += 1
                uci, hs = r["move"], r["score"]
                log.append([uci, hs, round(used / 60.15, 1), r["nodes"], r["depth"]])
                if not h_rem:
                    w, end = float(not her_white), "HERACLES_FLAG"
                    break
            else:
                mtg = 40 - o_done % 40
                wt, bt = (o_rem, h_rem / 60.15) if board.turn else (h_rem / 60.15, o_rem)
                uci, used, s, nodes, depth = opp.go(fen, moves, wt, bt, mtg, o_rem + 30)
                o_rem -= used
                hs = None if s is None else -s
                log.append([uci, s, round(used, 2), nodes, depth])
                if o_rem < -0.25:
                    w, end = float(her_white), "OPPONENT_FLAG"
                    break
                o_done += 1
                if o_done % 40 == 0:
                    o_rem = max(o_rem, 0) + period
            for sgn in (1, -1):
                streak[sgn] = streak[sgn] + 1 if hs is not None and sgn * hs >= WIN else 0
            mv = chess.Move.from_uci(uci)
            if mv not in board.legal_moves:
                w, end = float((board.turn != her) == her_white), "ILLEGAL"
                break
            board.push(mv)
            moves.append(uci)
            mac.play_move(uci)
    finally:
        mac.close()
        opp.close()
    return dict(engine=name, her_white=her_white, score=w if her_white else 1 - w, end=end, plies=len(moves), nps=nps,
                period=round(period, 1), wall=round(time.time() - t0), hot=round(waited), log=log)


def init(q, disk, fast):
    core = q.get()
    os.sched_setaffinity(0, {core})
    tb = chess.syzygy.open_tablebase(TB[0])
    tmp = f"/tmp/opencode/engrun/{core}"
    os.makedirs(tmp, exist_ok=True)
    G.update(tb=tb, disk=disk, fast=fast, tmp=tmp)


def work(job):
    k, name, line, fen, white = job
    for attempt in range(3):
        try:
            return dict(k=k, line=line, fen=fen, **play(name, fen, white))
        except (TimeoutError, EOFError, RuntimeError, OSError) as e:
            err = f"{type(e).__name__}: {e}"
    return dict(k=k, line=line, fen=fen, engine=name, her_white=white, error=err)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("disk")
    ap.add_argument("--pairs", type=int, required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--engines", default="strong")
    ap.add_argument("--fast", type=float, default=0)
    ap.add_argument("--seed", type=int, default=20261229)
    a = ap.parse_args()
    names = CFG["pools"].get(a.engines) or a.engines.split(",")
    rng = random.Random(a.seed)
    fens = BOOK.read_text().split("\n")[:a.pairs]
    order = []
    while len(order) < a.pairs:
        rng.shuffle(names)
        order += names
    jobs = [(2 * p + c, order[p], p, fens[p], c == 0) for p in range(a.pairs) for c in (0, 1)]
    done = {json.loads(l)["k"] for l in open(a.out) if '"error"' not in l} if os.path.exists(a.out) else set()
    q = mp.Queue()
    for c in ([0, 2, 4, 6, 8, 10] + [1, 3, 5, 7, 9, 11])[:a.workers]:
        q.put(c)
    with mp.Pool(a.workers, init, (q, a.disk, a.fast)) as pool, open(a.out, "a") as f:
        for r in pool.imap_unordered(work, [j for j in jobs if j[0] not in done]):
            f.write(json.dumps(r) + "\n")
            f.flush()
            print(time.strftime("%H:%M"), r["k"], r["engine"], "W" if r["her_white"] else "B", r.get("score"), r.get("end", r.get("error")),
                  r.get("plies"), f"{r.get('wall')}s nps={r.get('nps')} T={r.get('period')} hot={r.get('hot')}s", flush=True)


if __name__ == "__main__":
    main()
