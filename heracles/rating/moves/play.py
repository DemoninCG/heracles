"""Heracles' move in every sampled position, on the emulated Mac Plus at its tournament budget.

One search per position from an empty hash table: soft limit 9,800 ticks and hard limit 19,600 (163 s and 327 s), the
limits trials/pairs.py sets on average in cyclic 40/2; the released engines then use about 179 s a move. No book.

  python play.py POSITIONS.jsonl OUT.jsonl WORKERS NAME=DISK [NAME=DISK ...]
"""
import json, multiprocessing as mp, sys, time
sys.path.insert(0, "/home/corban/heracles/heracles/match")
from mac_driver import HeraclesMacWorker

SOFT, HARD = 9800, 19600
W = {}


def init(disks):
    W["disks"] = disks


def work(job):
    name, rows = job
    w = HeraclesMacWorker(W["disks"][name])
    out = []
    for i, fen in rows:
        w.new_game()
        w.set_fen(fen)
        r = w.search(SOFT, HARD, max_nodes=0)
        out.append((i, name, r["move"], r["score"], r["nodes"], r["ticks"]))
    w.close()
    return out


def main():
    src, dst, workers = sys.argv[1], sys.argv[2], int(sys.argv[3])
    disks = dict(a.split("=", 1) for a in sys.argv[4:])
    rows = [(r["id"], r["fen"]) for r in map(json.loads, open(src))]
    jobs = [(n, rows[k:k + 40]) for n in disks for k in range(0, len(rows), 40)]
    t = time.time()
    with mp.Pool(workers, init, (disks,)) as pool, open(dst, "w") as f:
        for done, res in enumerate(pool.imap_unordered(work, jobs), 1):
            for i, n, m, s, nodes, ticks in res:
                f.write(json.dumps(dict(id=i, engine=n, move=m, score=s, nodes=nodes, ticks=ticks)) + "\n")
            if done % 100 == 0:
                print(done, "/", len(jobs), round(time.time() - t), "s", flush=True)


if __name__ == "__main__":
    main()
