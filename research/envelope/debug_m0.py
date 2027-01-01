"""Diagnose M0_H112 vs H3.6: compare static eval distributions, game traces, and search depth."""
import os
import subprocess
import chess

PLAY = "research/envelope/build/play_env.exe"
MODEL = "research/envelope/models/M0_H112.envnet"
OPENINGS = [l.strip() for l in open("heracles/match/openings_6ply.fen") if l.strip()]

def start(m):
    p = subprocess.Popen([PLAY], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1, env=dict(os.environ, ENV_MODEL=m))
    p.stdin.write("isready\n")
    p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass
    return p

def go(p, fen, moves, nodes=4096):
    cmd = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "") + f"\ngo nodes {nodes}\n"
    p.stdin.write(cmd)
    p.stdin.flush()
    last_info = ""
    while True:
        l = p.stdout.readline().strip()
        if l.startswith("info depth "):
            last_info = l
        if l.startswith("bestmove "):
            return l.split()[1], last_info

eh, em = start("H"), start(MODEL)
depths_h, depths_m = [], []
for gi, fen in enumerate(OPENINGS[100:108]):
    b = chess.Board(fen)
    moves = []
    for p in (eh, em):
        p.stdin.write("ucinewgame\nisready\n")
        p.stdin.flush()
        while p.stdout.readline().strip() != "readyok":
            pass
    hist = []
    while not b.outcome(claim_draw=True) and len(moves) < 220:
        turn_m0 = (b.turn == chess.WHITE) if (gi % 2 == 0) else (b.turn == chess.BLACK)
        bm, info = go(em if turn_m0 else eh, fen, moves, 4096)
        parts = info.split()
        d = int(parts[parts.index("depth") + 1]) if "depth" in parts else 0
        if "cp" in parts:
            sc = int(parts[parts.index("cp") + 1])
        elif "mate" in parts:
            sc = 29000 if int(parts[parts.index("mate") + 1]) > 0 else -29000
        else:
            sc = 0
        (depths_m if turn_m0 else depths_h).append(d)
        hist.append((len(moves), "M0" if turn_m0 else "H ", bm, d, sc, b.fen()))
        b.push(chess.Move.from_uci(bm))
        moves.append(bm)
    o = b.outcome(claim_draw=True)
    res = o.result() if o else "cap"
    term = o.termination.name if o else "cap"
    m0_side = "W" if gi % 2 == 0 else "B"
    print(f"Game {gi} (M0={m0_side}): {res} ({len(moves)} plies, {term})")
    # Print where H and M0 strongly disagree or where eval blows up
    for ply, who, bm, d, sc, pos_fen in hist:
        if ply < 8 or ply % 10 == 0 or abs(sc) > 300:
            print(f"  ply {ply:3d} {who} {bm:5s} d={d:2d} sc={sc:+6d}")
            if abs(sc) > 600 and ply > 10:
                # Ask BOTH engines for depth 1 static-ish eval on this position!
                _, ih = go(eh, pos_fen, [], 64)
                _, im = go(em, pos_fen, [], 64)
                print(f"    @ply {ply} H64: {ih}")
                print(f"    @ply {ply} M64: {im}")
                break

print(f"\nMean depth at 4096 nodes: H={sum(depths_h)/len(depths_h):.2f}  M0={sum(depths_m)/len(depths_m):.2f}")
for p in (eh, em):
    p.stdin.write("quit\n")
    p.stdin.flush()
    p.wait()
