"""Streaming Stockfish labeller: cat|FEN4 lines -> 'FEN4 | white_cp | -1' + sidecar 'cat white_cp w d l' (WDL per mille, White POV).
Usage: sf_label_stream.py <in> <out.epd> <out.side> <depth|nN> <workers> [append]"""
import os, sys, subprocess, threading, queue, time, shutil
SF = os.environ.get("STOCKFISH", "/home/corban/heracles_review_work/stockfish_dl/stockfish/stockfish-linux-x86-64-universal")
if not shutil.which(SF):
    raise SystemExit("Set STOCKFISH to the Stockfish executable.")
inp, out_epd, out_side, LIM, NW = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
GO = f"go nodes {LIM[1:]}" if LIM.startswith("n") else f"go depth {LIM}"
MODE = "a" if (len(sys.argv) > 6 and sys.argv[6] == "append") else "w"
CHUNK, MATE_CP = 500, 10000
rows = [l.rstrip("\n").split("|", 1) for l in open(inp)]
q = queue.Queue()
for i in range(0, len(rows), CHUNK): q.put(rows[i:i + CHUNK])
lock = threading.Lock(); fe = open(out_epd, MODE); fs = open(out_side, MODE); done = [0]; t0 = time.time()
def worker():
    p = subprocess.Popen([SF], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
    p.stdin.write("uci\nsetoption name Hash value 16\nsetoption name Threads value 1\nsetoption name UCI_ShowWDL value true\nisready\n"); p.stdin.flush()
    while p.stdout.readline().strip() != "readyok": pass
    while True:
        try: chunk = q.get_nowait()
        except queue.Empty: break
        res = []
        for cat, fen4 in chunk:
            p.stdin.write(f"position fen {fen4} 0 1\n{GO}\n"); p.stdin.flush()
            sc = wdl = None
            while True:
                ln = p.stdout.readline()
                if not ln: break
                if ln.startswith("info") and " score " in ln and " lowerbound" not in ln and " upperbound" not in ln:
                    t = ln.split()
                    if "cp" in t: sc = int(t[t.index("cp") + 1])
                    elif "mate" in t: m = int(t[t.index("mate") + 1]); sc = MATE_CP if m > 0 else -MATE_CP
                    if "wdl" in t: i = t.index("wdl"); wdl = (int(t[i+1]), int(t[i+2]), int(t[i+3]))
                elif ln.startswith("bestmove"): break
            if sc is None or wdl is None: continue
            if fen4.split()[1] == "b": sc = -sc; wdl = (wdl[2], wdl[1], wdl[0])
            res.append((cat, fen4, sc, wdl))
        with lock:
            fe.write("".join(f"{f} | {s} | -1\n" for _, f, s, _ in res))
            fs.write("".join(f"{c} {s} {w[0]} {w[1]} {w[2]}\n" for c, _, s, w in res))
            fe.flush(); fs.flush(); done[0] += len(res)
    p.stdin.write("quit\n"); p.stdin.flush(); p.wait()
ts = [threading.Thread(target=worker) for _ in range(NW)]
[t.start() for t in ts]; [t.join() for t in ts]
fe.close(); fs.close()
print(f"labelled {done[0]} of {len(rows)} positions ({GO}) in {time.time() - t0:.0f}s")
