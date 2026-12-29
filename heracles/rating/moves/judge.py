"""Stockfish 19 values for the best move and for every move anyone chose, at equal nodes.

Each position gets one full-width search and one `searchmoves` search per distinct candidate, all from a cleared hash
with NODES nodes. Values are centipawns from the mover's side (mates as +-10000).

  python judge.py POSITIONS.jsonl MOVES.jsonl OUT.jsonl WORKERS [NODES [ENGINE [COUNT]]]

ENGINE: another UCI judge, to test whether the result depends on Stockfish 19 (one of the teachers of Heracles' network).
COUNT: only the first COUNT positions; the file is in random order.
"""
import collections, json, multiprocessing as mp, os, subprocess, sys, time

SF = "/home/corban/engines/stockfish/stockfish/stockfish-linux-x86-64-universal"
E = {}


def init(nodes, engine=SF):
    p = subprocess.Popen([engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    E.update(p=p, nodes=nodes)
    say("uci", "setoption name Hash value 32", "isready")
    until("readyok")


def say(*lines):
    E["p"].stdin.write("\n".join(lines) + "\n")


def until(word):
    last = None
    for line in E["p"].stdout:
        if line.startswith("info") and " score " in line and "bound" not in line:
            last = line
        if line.startswith(word):
            return line, last
    raise RuntimeError("engine died")


def value(fen, only=None):
    say("ucinewgame", "position fen " + fen, f"go nodes {E['nodes']}" + (f" searchmoves {only}" if only else ""))
    best, info = until("bestmove")
    kind, v = info.split(" score ")[1].split()[:2]
    v = int(v)
    return best.split()[1], v if kind == "cp" else (10000 if v > 0 else -10000)


def work(job):
    i, fen, moves = job
    best, v = value(fen)
    vals = {best: v}
    for m in moves:
        if m not in vals:
            vals[m] = value(fen, m)[1]
    return dict(id=i, best=best, values=vals)


def main():
    pos, mov, dst, workers = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    nodes = int(sys.argv[5]) if len(sys.argv) > 5 else 200000
    engine = sys.argv[6] if len(sys.argv) > 6 else SF
    count = int(sys.argv[7]) if len(sys.argv) > 7 else None
    want = collections.defaultdict(set)
    fens = {}
    for r in map(json.loads, open(pos)):
        fens[r["id"]] = r["fen"]
        want[r["id"]].add(r["move"])
    for r in map(json.loads, open(mov)):
        want[r["id"]].add(r["move"])
    have = {json.loads(l)["id"] for l in open(dst)} if os.path.exists(dst) else set()
    jobs = [(i, fens[i], sorted(want[i])) for i in list(fens)[:count] if i not in have]
    t = time.time()
    with mp.Pool(workers, init, (nodes, engine)) as pool, open(dst, "a") as f:
        for n, r in enumerate(pool.imap_unordered(work, jobs, chunksize=8), 1):
            f.write(json.dumps(r) + "\n")
            if n % 2000 == 0:
                f.flush()
                print(n, "/", len(jobs), round(time.time() - t), "s", flush=True)


if __name__ == "__main__":
    main()
