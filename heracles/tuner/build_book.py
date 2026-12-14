#!/home/corban/chessmaster/.venv/bin/python3
"""Build a compact 40 KB (5,000-entry) Patricia-5.1-verified GM Opening Book for Heracles 68000."""

import collections
import concurrent.futures
import csv
import io
import os
import subprocess
import time
import chess
import chess.pgn

TSV_PATH = "/home/corban/chessmaster/eval/data/lichess_openings.tsv"
PATRICIA = "/home/corban/chessmaster/eval/engines/patricia/patricia"
UCI_BIN  = os.path.abspath(os.path.join(os.path.dirname(__file__), "../engine/heracles_uci"))
OUT_H    = os.path.abspath(os.path.join(os.path.dirname(__file__), "../engine/book_data.h"))

MAX_ENTRIES = 5000  # 5000 * 8 bytes = 40,000 bytes (~39 KB on floppy!)
PATRICIA_DEPTH = 9
N_WORKERS = 12


def verify_chunk(fens):
    proc = subprocess.Popen(
        [PATRICIA],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    proc.stdin.write("uci\nsetoption name Hash value 32\nisready\n")
    proc.stdin.flush()
    while True:
        ln = proc.stdout.readline()
        if not ln or ln.strip() == "readyok":
            break

    res = []
    for fen in fens:
        proc.stdin.write(f"position fen {fen}\ngo depth {PATRICIA_DEPTH}\n")
        proc.stdin.flush()
        sc = None
        best = None
        while True:
            ln = proc.stdout.readline()
            if not ln:
                break
            if " score cp " in ln:
                sc = int(ln.split(" score cp ")[1].split()[0])
            elif " score mate " in ln:
                m = int(ln.split(" score mate ")[1].split()[0])
                sc = 10000 if m > 0 else -10000
            elif ln.startswith("bestmove"):
                parts = ln.split()
                if len(parts) >= 2:
                    best = parts[1]
                break
        if best and best != "(none)" and sc is not None and abs(sc) <= 130:
            res.append((fen, best, sc))

    proc.stdin.write("quit\n")
    proc.stdin.flush()
    proc.wait(timeout=3)
    return res


def main():
    t0 = time.monotonic()
    # 1. Collect position frequencies across all 3,866 named ECO openings (plies 0..14)
    pos_freq = collections.Counter()
    pos_fen = {}
    with open(TSV_PATH, "r", encoding="utf-8-sig") as f:
        r = csv.DictReader(f, delimiter="\t")
        for row in r:
            pgn = row.get("pgn", "").strip()
            if not pgn:
                continue
            game = chess.pgn.read_game(io.StringIO(pgn))
            if not game:
                continue
            b = game.board()
            for ply, mv in enumerate(game.mainline_moves()):
                if ply > 14:
                    break
                key = " ".join(b.fen().split()[:4])
                pos_freq[key] += 1
                if key not in pos_fen:
                    pos_fen[key] = b.fen()
                b.push(mv)
            # Also add final position if ply <= 14
            if len(b.move_stack) <= 14:
                key = " ".join(b.fen().split()[:4])
                pos_freq[key] += 1
                if key not in pos_fen:
                    pos_fen[key] = b.fen()

    # Prioritize the most common opening positions (always includes startpos & all mainlines!)
    top_keys = [k for k, _ in pos_freq.most_common(MAX_ENTRIES + 800)]
    fens = [pos_fen[k] for k in top_keys]
    print(f"Collected {len(pos_freq):,} unique opening positions; verifying top {len(fens):,} with Patricia 5.1 @ depth {PATRICIA_DEPTH}...", flush=True)

    chunk_sz = (len(fens) + N_WORKERS - 1) // N_WORKERS
    chunks = [fens[i:i + chunk_sz] for i in range(0, len(fens), chunk_sz)]
    verified = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
        for res in ex.map(verify_chunk, chunks):
            verified.extend(res)

    verified = verified[:MAX_ENTRIES]
    print(f"Verified {len(verified):,} sound GM book positions in {time.monotonic()-t0:.1f}s; computing Heracles 48-bit Zobrist keys...", flush=True)

    # 2. Convert (fen, best_uci) -> exact Heracles (hash32, hash_hi16, HMove16)
    inp = "".join(f"{fen} | {mv}\n" for fen, mv, _sc in verified)
    out = subprocess.check_output([UCI_BIN, "bookhash"], input=inp, text=True)

    entries = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        h32 = int(parts[0], 16)
        h16 = int(parts[1], 16)
        mv  = int(parts[2], 16)
        key48 = (h32 << 16) | h16
        entries[key48] = (h32, h16, mv)

    sorted_keys = sorted(entries.keys())
    with open(OUT_H, "w") as out_f:
        out_f.write(f"/* Auto-generated Patricia-5.1-verified GM Opening Book ({len(sorted_keys)} entries, {len(sorted_keys)*8} bytes) */\n")
        out_f.write("#ifndef HERACLES_BOOK_DATA_H\n#define HERACLES_BOOK_DATA_H\n\n")
        out_f.write("#include \"types.h\"\n\n")
        out_f.write("typedef struct {\n    uint32_t hash;\n    uint16_t hash_hi;\n    HMove    move;\n} BookEntry;\n\n")
        out_f.write(f"#define BOOK_COUNT {len(sorted_keys)}u\n\n")
        out_f.write("static const BookEntry BOOK_ENTRIES[BOOK_COUNT] = {\n")
        for idx, k in enumerate(sorted_keys):
            h32, h16, mv = entries[k]
            comma = "," if idx + 1 < len(sorted_keys) else ""
            out_f.write(f"    {{ 0x{h32:08X}u, 0x{h16:04X}u, 0x{mv:04X}u }}{comma}\n")
        out_f.write("};\n\n#endif /* HERACLES_BOOK_DATA_H */\n")

    print(f"Wrote {len(sorted_keys):,} sorted book entries ({len(sorted_keys)*8:,} bytes) to {OUT_H}")


if __name__ == "__main__":
    main()
