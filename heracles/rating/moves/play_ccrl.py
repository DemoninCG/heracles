"""Moves of CCRL-listed engines in the test positions, at CCRL 40/15 speed: more points for the CCRL -> FIDE line than 3.3 and 3.6 give.

Each engine gets the first N rows of baseline.jsonl (positions of present-day FIDE-rated players), one search per position from a fresh
process, so an empty hash table, as in play.py. Time: the average move of 40 in 15 minutes on an i7-4770K (22.5 s), times SHARE, the
part of that average the engine used in these stages of its games against Heracles (Crafty played none: 1). Before every ten positions Stockfish 10 is
benched on the worker's own core, with the other workers busy, and the time rescaled (gauntlet.py). No book, no tablebases, one thread.

  python play_ccrl.py OUT.jsonl N WORKERS ENGINE [ENGINE ...]
A rerun resumes. Engines take turns, so all have nearly equal numbers of positions at any time.
"""
import json, multiprocessing as mp, os, re, subprocess, sys, time
from pathlib import Path
import chess
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gauntlet"))
import gauntlet as T

SHARE = {"ceechess-1.3.2": 1.00, "loki-3.5.0": 1.00, "fruit-2.1": 1.01, "monolith-1.0": 1.12}     # others: 1. Monolith stops early: at 1.12 it uses .88
CHUNK = 10


class Crafty(T.Uci):
    """Crafty speaks xboard, not UCI. Its scores may be from White's side; only its moves are used."""
    def __init__(self, name):
        self.p = subprocess.Popen([f"{T.CFG['bin']}/{name}"], cwd=T.G["tmp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
        self.buf = b""
        self.say("xboard", "log off", "learn 0", "book off", "ponder off", "resign 0", "smpmt 0", f"hash {T.CFG['engines'][name]['hash']}M", "hashp 16M", "post", "ping 1")
        self.head = self.until("pong", 60)

    def one(self, fen, sec):
        self.say("setboard " + fen, f"st {sec:.0f}", "ping 2"); self.until("pong 2", 30)
        t0 = time.monotonic(); self.say("go")
        out = self.until("move ", sec + 60); used = time.monotonic() - t0
        info = [l.split() for l in out if re.match(r"\s*\d+\s+-?\d+\s+\d+\s+\d+\s", l)]
        d, s, _, n = (int(x) for x in info[-1][:4]) if info else (None,) * 4
        return chess.Board(fen).parse_san(out[-1].split()[1]).uci(), used, s, n, d


def one_uci(e, fen, sec):
    e.say("position fen " + fen); t0 = time.monotonic(); e.say(f"go movetime {sec * 1000:.0f}")
    out = e.until("bestmove", sec + 60); used = time.monotonic() - t0; s = n = d = None
    for l in out:
        m = re.search(r"score (cp|mate) (-?\d+)", l); s = (int(m[2]) if m[1] == "cp" else 10000 if int(m[2]) > 0 else -10000) if m else s
        m = re.search(r"\bnodes (\d+)", l); n = int(m[1]) if m else n
        m = re.search(r"\bdepth (\d+)", l); d = int(m[1]) if m else d
    return out[-1].split()[1], used, s, n, d


def init(q):
    core = q.get(); os.sched_setaffinity(0, {core}); os.nice(10)
    T.G["tmp"] = f"/tmp/opencode/engrun/{core}"; os.makedirs(T.G["tmp"], exist_ok=True)


def work(job):
    name, rows = job; T.cool(); nps = T.bench(); sec = SHARE.get(name, 1) * T.REF_T / 40 * T.REF_NPS / nps * float(os.environ.get("SPEED", 1)); out = []
    for i, fen in rows:
        hot, err = T.cool(), None
        for _ in range(3):
            e = None
            try:
                x = T.CFG["engines"][name].get("xboard"); e = Crafty(name) if x else T.Uci(name)
                mv, used, s, n, d = e.one(fen, sec) if x else one_uci(e, fen, sec)
                assert chess.Move.from_uci(mv) in chess.Board(fen).legal_moves, mv
                out.append(dict(id=i, engine=name, move=mv, score=s, nodes=n, depth=d, used=round(used, 2), given=round(sec, 2), nps=nps)); break
            except (TimeoutError, OSError, EOFError, ValueError, AssertionError) as x:
                err = f"{type(x).__name__}: {x}"
            finally:
                if e: e.close()
        else: out.append(dict(id=i, engine=name, error=err))
    return out


def main():
    dst, n, workers, names = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
    rows = [(r["id"], r["fen"]) for r in map(json.loads, open(HERE / "baseline.jsonl"))][:n]
    done = {(r["engine"], r["id"]) for r in map(json.loads, open(dst)) if "error" not in r} if os.path.exists(dst) else set()
    jobs = []
    for k in range(0, n, CHUNK):
        for name in names:
            todo = [x for x in rows[k:k + CHUNK] if (name, x[0]) not in done]
            if todo: jobs.append((name, todo))
    q = mp.Queue(); t = time.time(); total = sum(len(j[1]) for j in jobs); c = bad = 0
    for core in ([0, 2, 4, 6, 8, 10] + [1, 3, 5, 7, 9, 11])[:workers]: q.put(core)
    with mp.Pool(workers, init, (q,)) as pool, open(dst, "a") as f:
        for res in pool.imap_unordered(work, jobs):
            for r in res: f.write(json.dumps(r) + "\n"); c += 1; bad += "error" in r
            f.flush(); h = (time.time() - t) / 3600
            print(time.strftime("%d %b %H:%M"), f"{c}/{total}", res[0]["engine"], f"nps {res[-1].get('nps')} given {res[-1].get('given')} used {res[-1].get('used')} errors {bad}; {h:.2f} h, {h / c * (total - c):.1f} h left", flush=True)


if __name__ == "__main__":
    main()
