#!/usr/bin/env python3
"""Build a deep, connected 96 KB (~12,000-entry) Patricia-5.1-verified GM Opening Book for Heracles 2.0.

Strategy:
  1. Parse all 3,866 named ECO lines from lichess_openings.tsv (plies 0..18) to build
     a position frequency map and per-position ECO reply graph.
  2. Stage 1 (MultiPV=3, depth 13): Verify the top ~700 early positions (plies 0..6,
     including startpos and all 1..6-ply mainlines) with 2-3 candidate GM moves within
     20 cp for BOOK_MODE_VARIED while keeping PV1 highest weight for BOOK_MODE_BEST.
  3. Stage 2 (Connected BFS Tree Expansion, depth 13): Starting from Stage 1, push every
     book move, expand ALL ECO replies AND Patricia's top reply on mainlines so that
     Heracles stays continuously in book for 12-18 plies across every major opening!
  4. Stage 3 (Broad ECO Fill, depth 13): Fill remaining slots up to MAX_ENTRIES (12,000)
     with the highest-frequency named ECO positions (plies 0..18).
  5. Emit compact 8-byte entries { hash32, hash_hi8, weight, native_0x88_HMove } sorted
     by (hash32, hash_hi8, -weight).
"""

import collections
import concurrent.futures
import csv
import io
import json
import os
import subprocess
import time
import chess
import chess.pgn

TSV_PATH   = os.environ.get("LICHESS_OPENINGS", "/home/corban/chessmaster/eval/data/lichess_openings.tsv")
PATRICIA   = os.environ.get("PATRICIA", "/home/corban/chessmaster/eval/engines/patricia/patricia")
UCI_BIN    = os.path.abspath(os.path.join(os.path.dirname(__file__), "../engine/heracles_uci"))
if os.name == "nt":
    UCI_BIN += ".exe"
OUT_H      = os.path.abspath(os.path.join(os.path.dirname(__file__), "../engine/book_data.h"))
CACHE_JSON = os.path.abspath(os.path.join(os.path.dirname(__file__), "data/book_verified_d13.json"))

MAX_ENTRIES = 5100   # 5,100 * 7 bytes = 35,700 bytes (~34.9 KB; leaves >=12 KB free on 800 KB floppy!)
PATRICIA_DEPTH = 13
N_WORKERS = 12


def fen_key(b):
    """Canonical 4-field FEN key (with EP square normalized to legal EP only, matching board.c)."""
    parts = b.fen().split()
    if parts[3] != "-" and not b.has_legal_en_passant():
        parts[3] = "-"
    return " ".join(parts[:4])


def parse_multipv_chunk(items, depth=PATRICIA_DEPTH, multipv=3):
    """items: list of (key, fen, ply). Returns dict key -> [(uci_move, score_cp, weight), ...]."""
    proc = subprocess.Popen(
        [PATRICIA],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    proc.stdin.write(f"uci\nsetoption name Hash value 32\nsetoption name MultiPV value {multipv}\nisready\n")
    proc.stdin.flush()
    while True:
        ln = proc.stdout.readline()
        if not ln or ln.strip() == "readyok":
            break

    out = {}
    for key, fen, ply in items:
        proc.stdin.write(f"position fen {fen}\ngo depth {depth}\n")
        proc.stdin.flush()
        pvs = {}  # multipv_idx -> (score_cp, first_move)
        best = None
        while True:
            ln = proc.stdout.readline()
            if not ln:
                break
            if ln.startswith("info ") and " pv " in ln and "lowerbound" not in ln and "upperbound" not in ln:
                parts = ln.split()
                mpv = 1
                if "multipv" in parts:
                    try:
                        mpv = int(parts[parts.index("multipv") + 1])
                    except (ValueError, IndexError):
                        pass
                sc = None
                if "cp" in parts:
                    try:
                        sc = int(parts[parts.index("cp") + 1])
                    except (ValueError, IndexError):
                        pass
                elif "mate" in parts:
                    try:
                        m = int(parts[parts.index("mate") + 1])
                        sc = 10000 if m > 0 else -10000
                    except (ValueError, IndexError):
                        pass
                pv_i = parts.index("pv")
                if sc is not None and pv_i + 1 < len(parts):
                    pvs[mpv] = (sc, parts[pv_i + 1])
            elif ln.startswith("bestmove"):
                parts = ln.split()
                if len(parts) >= 2:
                    best = parts[1]
                break

        if not pvs and best and best != "(none)":
            pvs[1] = (0, best)
        if 1 not in pvs:
            continue
        sc1, mv1 = pvs[1]
        limit = 140 if ply <= 8 else 175
        if abs(sc1) > limit:
            continue

        kept = [(mv1, sc1, 100)]
        seen = {mv1}
        if multipv > 1:
            for k in sorted(pvs.keys()):
                if k == 1:
                    continue
                sck, mvk = pvs[k]
                if mvk in seen or abs(sck) > limit:
                    continue
                drop = sc1 - sck
                if drop <= 10:
                    w = 60 if k == 2 else 35
                elif drop <= 20:
                    w = 28 if k == 2 else 18
                else:
                    continue
                kept.append((mvk, sck, w))
                seen.add(mvk)
        out[key] = kept

    proc.stdin.write("quit\n")
    proc.stdin.flush()
    proc.wait(timeout=3)
    return out


def run_parallel(items, depth=PATRICIA_DEPTH, multipv=1):
    if not items:
        return {}
    chunk_sz = max(1, (len(items) + N_WORKERS - 1) // N_WORKERS)
    chunks = [items[i:i + chunk_sz] for i in range(0, len(items), chunk_sz)]
    merged = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
        futs = [ex.submit(parse_multipv_chunk, ch, depth, multipv) for ch in chunks]
        for fut in futs:
            merged.update(fut.result())
    return merged


def build_verified_from_scratch(t0):
    # 1. Parse all 3,866 named ECO lines up to ply 18
    pos_freq = collections.Counter()
    pos_fen = {}
    pos_ply = {}
    eco_moves = collections.defaultdict(collections.Counter)  # key -> Counter(uci_move)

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
                if ply > 18:
                    break
                k = fen_key(b)
                pos_freq[k] += 1
                if k not in pos_fen:
                    pos_fen[k] = b.fen()
                    pos_ply[k] = ply
                else:
                    pos_ply[k] = min(pos_ply[k], ply)
                eco_moves[k][mv.uci()] += 1
                b.push(mv)
            if len(b.move_stack) <= 18:
                k = fen_key(b)
                pos_freq[k] += 1
                if k not in pos_fen:
                    pos_fen[k] = b.fen()
                    pos_ply[k] = len(b.move_stack)

    # Always ensure startpos and all major 1-ply openings exist in pos_fen
    b0 = chess.Board()
    k0 = fen_key(b0)
    pos_fen[k0] = b0.fen()
    pos_ply[k0] = 0
    pos_freq[k0] = max(pos_freq[k0], 10000)
    for m1 in ("e2e4", "d2d4", "c2c4", "g1f3", "g2g3", "b2b3", "f2f4", "b1c3"):
        b1 = b0.copy()
        b1.push_uci(m1)
        k1 = fen_key(b1)
        pos_fen[k1] = b1.fen()
        pos_ply[k1] = 1
        pos_freq[k1] = max(pos_freq[k1], 500)
        eco_moves[k0][m1] += 100

    print(f"Parsed {len(pos_freq):,} unique ECO positions (plies 0..18) in {time.monotonic()-t0:.1f}s", flush=True)

    verified = {}  # key -> [(uci, sc, wt), ...]
    tested = set()

    # 2. Stage 1: MultiPV=3 on top 550 early positions (plies 0..6) for rich GM variety + strong roots
    stage1_keys = [k for k, _ in pos_freq.most_common() if pos_ply[k] <= 6][:550]
    stage1_items = [(k, pos_fen[k], pos_ply[k]) for k in stage1_keys]
    tested.update(stage1_keys)
    print(f"Stage 1: MultiPV=3 depth {PATRICIA_DEPTH} on {len(stage1_items)} early mainline positions...", flush=True)
    res1 = run_parallel(stage1_items, depth=PATRICIA_DEPTH, multipv=3)
    verified.update(res1)
    print(f"  -> {len(verified)} positions ({sum(len(v) for v in verified.values())} moves) in {time.monotonic()-t0:.1f}s", flush=True)

    # 3. Stage 2: Connected BFS Tree Expansion!
    # Guarantee that after Heracles plays ANY verified book move, ALL common opponent replies
    # (and Patricia's top mainline reply when ply <= 13) ALSO have a verified Heracles reply!
    frontier = list(verified.keys())
    for wave in range(1, 8):
        next_cands = {}  # key -> (priority, fen, ply)
        opp_need_reply = {}  # opp_key -> (priority, fen, ply) when opp_key has no ECO moves & ply <= 12

        for k in frontier:
            if k not in verified:
                continue
            ply = pos_ply.get(k, 16)
            if ply >= 15:
                continue
            b = chess.Board(pos_fen[k])
            parent_prio = pos_freq.get(k, 1)
            for idx, (mv_uci, _sc, _wt) in enumerate(verified[k]):
                # Expand PV1 deeply, secondary PVs slightly shallower
                if idx > 0 and ply >= 8:
                    continue
                try:
                    mv = chess.Move.from_uci(mv_uci)
                    if mv not in b.legal_moves:
                        continue
                except ValueError:
                    continue
                b1 = b.copy()
                b1.push(mv)
                k1 = fen_key(b1)
                if k1 not in pos_fen:
                    pos_fen[k1] = b1.fen()
                    pos_ply[k1] = ply + 1

                # Collect opponent replies from ECO graph (top replies by frequency)
                replies = eco_moves.get(k1)
                if replies:
                    top_r = replies.most_common(6 if ply <= 6 else (4 if ply <= 10 else 2))
                    for r_uci, r_cnt in top_r:
                        try:
                            rmv = chess.Move.from_uci(r_uci)
                            if rmv not in b1.legal_moves:
                                continue
                        except ValueError:
                            continue
                        b2 = b1.copy()
                        b2.push(rmv)
                        k2 = fen_key(b2)
                        if k2 not in pos_fen:
                            pos_fen[k2] = b2.fen()
                            pos_ply[k2] = ply + 2
                        if k2 not in tested:
                            prio = parent_prio + r_cnt * 10 + (20 - ply) * 5
                            if k2 not in next_cands or prio > next_cands[k2][0]:
                                next_cands[k2] = (prio, pos_fen[k2], pos_ply[k2])
                elif ply <= 11 and k1 not in tested:
                    # Heracles' Patricia move left ECO — also verify opponent's side so tree stays connected!
                    prio = parent_prio + (20 - ply) * 4
                    if k1 not in opp_need_reply or prio > opp_need_reply[k1][0]:
                        opp_need_reply[k1] = (prio, b1.fen(), ply + 1)

                # Also directly include k1 itself if it's a reachable opponent turn (covers both colors!)
                if k1 not in tested and ply <= 13:
                    prio = parent_prio + (20 - ply) * 6
                    if k1 not in next_cands or prio > next_cands[k1][0]:
                        next_cands[k1] = (prio, pos_fen[k1], pos_ply[k1])

        # Merge opp_need_reply into next_cands
        for k, val in opp_need_reply.items():
            if k not in next_cands or val[0] > next_cands[k][0]:
                next_cands[k] = val

        if not next_cands:
            break

        cur_entries = sum(len(v) for v in verified.values())
        rem_budget = MAX_ENTRIES - cur_entries
        if rem_budget <= 2500:
            break

        wave_cap = min(1400, rem_budget - 2000)
        sorted_cands = sorted(next_cands.items(), key=lambda kv: -kv[1][0])[:wave_cap]
        wave_items = [(k, fen, ply) for k, (_pr, fen, ply) in sorted_cands]
        for k, _, _ in wave_items:
            tested.add(k)

        print(f"Stage 2 Wave {wave}: verifying {len(wave_items)} connected tree nodes @ depth {PATRICIA_DEPTH}...", flush=True)
        wres = run_parallel(wave_items, depth=PATRICIA_DEPTH, multipv=1)
        verified.update(wres)
        frontier = list(wres.keys())
        print(f"  -> +{len(wres)} connected (total {len(verified)} pos / {sum(len(v) for v in verified.values())} moves, {time.monotonic()-t0:.1f}s)", flush=True)

    # 4. Stage 3: Broad ECO Fill up to MAX_ENTRIES
    cur_entries = sum(len(v) for v in verified.values())
    rem_budget = MAX_ENTRIES - cur_entries
    if rem_budget > 0:
        fill_keys = [k for k, _ in pos_freq.most_common() if k not in tested][:rem_budget + 900]
        fill_items = [(k, pos_fen[k], pos_ply[k]) for k in fill_keys]
        tested.update(fill_keys)
        print(f"Stage 3 Broad ECO Fill: verifying {len(fill_items)} ECO positions @ depth {PATRICIA_DEPTH}...", flush=True)
        fres = run_parallel(fill_items, depth=PATRICIA_DEPTH, multipv=1)
        for k, _, _ in fill_items:
            if k in fres:
                if cur_entries + len(fres[k]) > MAX_ENTRIES:
                    break
                verified[k] = fres[k]
                cur_entries += len(fres[k])
        print(f"  -> Final book: {len(verified)} unique positions, {cur_entries} move entries in {time.monotonic()-t0:.1f}s", flush=True)

    # 5. Cache verified positions to JSON before hashing
    os.makedirs(os.path.dirname(CACHE_JSON), exist_ok=True)
    with open(CACHE_JSON, "w") as cf:
        json.dump({"pos_fen": {k: pos_fen[k] for k in verified}, "verified": verified}, cf)
    print(f"Cached verified book to {CACHE_JSON}", flush=True)
    return pos_fen, verified


def main():
    import sys
    t0 = time.monotonic()

    if "--from-cache" in sys.argv and os.path.exists(CACHE_JSON):
        print(f"Loading cached Patricia-5.1 depth-{PATRICIA_DEPTH} book from {CACHE_JSON}...", flush=True)
        with open(CACHE_JSON) as cf:
            data = json.load(cf)
        pos_fen = data["pos_fen"]
        verified_all = data["verified"]
        # Prioritize connected tree entries in insertion order (Stage 1 roots + Stage 2 BFS waves first!)
        verified = {}
        cur = 0
        for k, mvs in verified_all.items():
            if cur + len(mvs) > MAX_ENTRIES:
                if cur < MAX_ENTRIES:
                    verified[k] = [mvs[0]]
                    cur += 1
                break
            verified[k] = mvs
            cur += len(mvs)
        print(f"Selected {len(verified):,} highest-priority connected positions ({cur:,} move entries)", flush=True)
    else:
        pos_fen, verified = build_verified_from_scratch(t0)

    # 6. Convert (fen, uci_move) -> exact Heracles (hash32, hash_hi16, native_0x88_HMove)
    flat = []
    for k, mvs in verified.items():
        fen = pos_fen[k]
        for mv_uci, _sc, wt in mvs:
            flat.append((fen, mv_uci, wt))

    inp = "".join(f"{fen} | {mv}\n" for fen, mv, _wt in flat)
    out = subprocess.check_output([UCI_BIN, "bookhash"], input=inp, text=True)
    lines = out.splitlines()
    assert len(lines) == len(flat), f"bookhash mismatch: {len(lines)} vs {len(flat)}"

    # Deduplicate by (hash32, hash_hi4, move), keeping max weight (scaled 1..15)
    by_key_mv = {}
    skipped = 0
    for line, (_fen, _mv_uci, wt) in zip(lines, flat):
        parts = line.split()
        if len(parts) != 3:
            skipped += 1
            continue
        h32 = int(parts[0], 16)
        h16 = int(parts[1], 16)
        h4  = h16 & 0x0F
        mv  = int(parts[2], 16)
        wt4 = max(1, min(15, (wt * 15 + 50) // 100))
        km = (h32, h4, mv)
        if km not in by_key_mv or wt4 > by_key_mv[km]:
            by_key_mv[km] = wt4
    if skipped:
        print(f"Note: skipped {skipped} unhashable move entries cleanly", flush=True)

    # Sort ascending by hash32, then descending by weight (best move first within same key!)
    entries = sorted(
        [(h32, h4, wt4, mv) for (h32, h4, mv), wt4 in by_key_mv.items()],
        key=lambda e: (e[0], -e[2], e[1], e[3]),
    )[:MAX_ENTRIES]

    with open(OUT_H, "w") as out_f:
        out_f.write(
            f"/* Auto-generated Patricia-5.1 (depth {PATRICIA_DEPTH}) Connected GM Opening Book "
            f"({len(entries)} entries, {len(entries)*7} bytes split-array) */\n"
        )
        out_f.write("#ifndef HERACLES_BOOK_DATA_H\n#define HERACLES_BOOK_DATA_H\n\n")
        out_f.write("#include \"types.h\"\n\n")
        out_f.write(f"#define BOOK_COUNT {len(entries)}u\n\n")

        out_f.write("static const uint32_t BOOK_HASH[BOOK_COUNT] = {\n")
        for idx, (h32, _h4, _wt4, _mv) in enumerate(entries):
            sep = "," if idx + 1 < len(entries) else ""
            if idx % 6 == 0: out_f.write("    ")
            out_f.write(f"0x{h32:08X}u{sep}")
            out_f.write("\n" if (idx % 6 == 5 or idx + 1 == len(entries)) else " ")
        out_f.write("};\n\n")

        out_f.write("static const HMove BOOK_MOVE[BOOK_COUNT] = {\n")
        for idx, (_h32, _h4, _wt4, mv) in enumerate(entries):
            sep = "," if idx + 1 < len(entries) else ""
            if idx % 8 == 0: out_f.write("    ")
            out_f.write(f"0x{mv:04X}u{sep}")
            out_f.write("\n" if (idx % 8 == 7 or idx + 1 == len(entries)) else " ")
        out_f.write("};\n\n")

        out_f.write("static const uint8_t BOOK_META[BOOK_COUNT] = {\n")
        for idx, (_h32, h4, wt4, _mv) in enumerate(entries):
            meta = (h4 << 4) | (wt4 & 0x0F)
            sep = "," if idx + 1 < len(entries) else ""
            if idx % 12 == 0: out_f.write("    ")
            out_f.write(f"0x{meta:02X}u{sep}")
            out_f.write("\n" if (idx % 12 == 11 or idx + 1 == len(entries)) else " ")
        out_f.write("};\n\n#endif /* HERACLES_BOOK_DATA_H */\n")

    print(f"Wrote {len(entries):,} sorted book entries ({len(entries)*7:,} bytes) to {OUT_H}")


if __name__ == "__main__":
    main()
