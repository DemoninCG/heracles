#!/usr/bin/env python3
"""Measure Heracles's move quality against Stockfish (and optionally Patricia)
as an oracle, conditioned on position type.

Method
------
1. Draw a balanced, deterministic sample of positions from the existing
   `heracles_targeted_d6.epd` category dataset (plus 6-ply openings).
2. Ask Heracles (host x86-64 UCI build; search/eval is bit-exact with the
   68000 build) for its move at a fixed node budget. 100k nodes is the
   typical 40/2 Mac Plus budget (~580 NPS * ~173 s/move).
3. For each independent oracle engine, evaluate the position before and
   after Heracles's move at a fixed depth.  `cp_loss = max(0, best_cp -
   played_cp)` from the side-to-move's point of view, capped at 1000 cp.
   If Heracles chose the oracle's best move, loss is exactly 0.  SF's WDL
   model is also used for a bounded expected-score loss in percentage points.
4. Aggregate per-position results by the dataset's position categories and
   by derived tags (phase, material balance, tactics, oracle sharpness,
   oracle best-move type, etc.), with bootstrap 95% CIs.

Example
-------
python3 heracles/match/style_oracle.py \
  --engine /tmp/opencode/heracles-v32/heracles/engine/heracles_uci \
  --sample-per-cat 150 --nodes 100000 --depth 16 --workers 3 \
  --out-dir heracles/match/style_v32_analysis
"""

import argparse
import atexit
import json
import math
import multiprocessing as mp
import os
import random
import re
import subprocess
import sys
import time
from collections import defaultdict

import chess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_EPD = "/home/corban/heracles_review_work/dataset/heracles_targeted_d6.epd"
DEFAULT_CAT = "/home/corban/heracles_review_work/dataset/heracles_targeted_d6.cat"
DEFAULT_OPENINGS = os.path.join(HERE, "openings_6ply.fen")
DEFAULT_SF = os.environ.get("STOCKFISH", "/home/corban/engines/stockfish/stockfish/stockfish-linux-x86-64-universal")
DEFAULT_PAT = os.environ.get("PATRICIA", "/home/corban/chessmaster/eval/engines/patricia/patricia")
DEFAULT_ENGINE = os.path.join(HERE, "../engine/heracles_uci.exe" if os.name == "nt" else "../engine/heracles_uci")

CATEGORIES = [
    "mg_normal", "king_center", "opp_castle", "imbalance", "adv_passer",
    "pawn_end", "minor_end", "rook_end", "queen_end", "big_material",
    "other_end",
]

PIECE_VALUE = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9,
}
PHASE_WEIGHT = {
    chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 4,
}


def fen4_to_fen(fen4):
    fields = fen4.strip().split()
    if len(fields) == 4:
        return " ".join(fields + ["0", "1"])
    if len(fields) == 6:
        return " ".join(fields)
    raise ValueError(f"unexpected FEN field count: {fen4!r}")


def full_fen(fen):
    fields = fen.strip().split()
    if len(fields) == 4:
        return " ".join(fields + ["0", "1"])
    return " ".join(fields[:6])


def sample_positions(epd_path, cat_path, openings_path, sample_per_cat,
                     opening_n, seed=20261216):
    rng = random.Random(seed)
    # Reservoir sample over the large aligned EPD/category stream. We do not
    # validate every one of the 695k boards here; take a small surplus and
    # validate only the sampled candidates below.
    target = sample_per_cat
    reservoir = {c: [] for c in CATEGORIES}
    seen = {c: 0 for c in CATEGORIES}
    with open(epd_path, "r", errors="replace") as ef, \
            open(cat_path, "r", errors="replace") as cf:
        for line, cline in zip(ef, cf):
            cat = cline.strip()
            if cat not in reservoir:
                continue
            fen4 = line.split("|", 1)[0].strip()
            if not fen4:
                continue
            seen[cat] += 1
            bucket = reservoir[cat]
            if len(bucket) < target:
                bucket.append(fen4)
            else:
                j = rng.randrange(seen[cat])
                if j < target:
                    bucket[j] = fen4

    by_cat = {c: [] for c in CATEGORIES}
    for cat in CATEGORIES:
        # Sort by a deterministic hash-like shuffle then validate until enough.
        cand = list(reservoir[cat])
        rng.shuffle(cand)
        for fen4 in cand:
            fen = fen4_to_fen(fen4)
            try:
                b = chess.Board(fen)
            except Exception:
                continue
            if not b.is_valid() or b.is_game_over():
                continue
            if len(list(b.legal_moves)) < 2:
                continue
            by_cat[cat].append(fen)
        # If validation removed entries, top up from a second reservoir pass.
        if len(by_cat[cat]) < sample_per_cat:
            need = sample_per_cat - len(by_cat[cat])
            have = {f for f in by_cat[cat]}
            with open(epd_path, "r", errors="replace") as ef, \
                    open(cat_path, "r", errors="replace") as cf:
                extras = []
                for line, cline in zip(ef, cf):
                    if cline.strip() != cat:
                        continue
                    fen4 = line.split("|", 1)[0].strip()
                    try:
                        fen = fen4_to_fen(fen4)
                        b = chess.Board(fen)
                        if (fen not in have and b.is_valid() and not b.is_game_over()
                                and len(list(b.legal_moves)) >= 2):
                            extras.append(fen)
                    except Exception:
                        pass
                    if len(extras) >= need * 4:
                        break
                rng.shuffle(extras)
                for fen in extras:
                    if len(by_cat[cat]) >= sample_per_cat:
                        break
                    if fen not in have:
                        by_cat[cat].append(fen)
                        have.add(fen)
        by_cat[cat] = by_cat[cat][:sample_per_cat]

    positions = []
    for cat in CATEGORIES:
        for fen in by_cat[cat]:
            positions.append({"category": cat, "fen": fen, "source": "targeted_d6"})

    # Opening sample (book-off pure search).
    if opening_n > 0 and os.path.exists(openings_path):
        op_fens = [full_fen(l.strip()) for l in open(openings_path) if l.strip()]
        rng.shuffle(op_fens)
        got = 0
        for fen in op_fens:
            try:
                b = chess.Board(fen)
            except Exception:
                continue
            if not b.is_valid() or b.is_game_over():
                continue
            if len(list(b.legal_moves)) < 2:
                continue
            positions.append({"category": "opening_6ply", "fen": fen,
                              "source": "openings_6ply"})
            got += 1
            if got >= opening_n:
                break
    return positions


def static_features(fen):
    b = chess.Board(fen)
    turn = b.turn
    legal = list(b.legal_moves)
    n_moves = len(legal)

    # Material balance from side-to-move POV (standard pawn units).
    def mat(color):
        v = 0
        for pt, val in PIECE_VALUE.items():
            v += val * len(b.pieces(pt, color))
        return v
    diff_white = mat(chess.WHITE) - mat(chess.BLACK)
    stm_diff = diff_white if turn == chess.WHITE else -diff_white

    # Phase units (max 24 at start).
    phase = sum(PHASE_WEIGHT[pt] *
                (len(b.pieces(pt, chess.WHITE)) + len(b.pieces(pt, chess.BLACK)))
                for pt in PHASE_WEIGHT)
    if phase >= 20:
        phase_bucket = "early_full_material"
    elif phase >= 10:
        phase_bucket = "middlegame"
    else:
        phase_bucket = "endgame"

    in_check = b.is_check()
    any_capture = False
    win_capture = False
    any_check = False
    for m in legal:
        if b.is_capture(m):
            any_capture = True
            # Simple static winning-capture test: capture a higher-valued
            # piece, or capture an undefended enemy piece.
            victim_sq = m.to_square
            victim = b.piece_at(victim_sq)
            if b.is_en_passant(m):
                victim_val = 1
                victim_color = not turn
                defenders = 0  # conservative: treat ep as not automatic win
            else:
                victim_val = PIECE_VALUE.get(victim.piece_type, 0) if victim else 0
                victim_color = victim.color if victim else not turn
                defenders = len(b.attackers(victim_color, victim_sq))
            attacker = b.piece_at(m.from_square)
            attacker_val = PIECE_VALUE.get(attacker.piece_type, 0) if attacker else 0
            if victim_val > attacker_val or (victim_val > 0 and defenders == 0):
                win_capture = True
        if not any_check:
            try:
                if b.gives_check(m):
                    any_check = True
            except Exception:
                pass

    # Passed pawn for side to move.
    stm_has_passed = False
    for sq in b.pieces(chess.PAWN, turn):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        ok = True
        for esq in b.pieces(chess.PAWN, not turn):
            ef, er = chess.square_file(esq), chess.square_rank(esq)
            if abs(ef - f) <= 1:
                if (turn == chess.WHITE and er > r) or (turn == chess.BLACK and er < r):
                    ok = False
                    break
        if ok:
            stm_has_passed = True
            break

    # King location relative to its own castled squares.
    ksq = b.king(turn)
    kfile = chess.square_file(ksq)
    king_center = 2 <= kfile <= 5

    return {
        "turn": "white" if turn == chess.WHITE else "black",
        "n_legal": n_moves,
        "phase": phase,
        "phase_bucket": phase_bucket,
        "material_diff_stm": stm_diff,
        "in_check": in_check,
        "any_capture": any_capture,
        "win_capture": win_capture,
        "any_check": any_check,
        "stm_has_passed": stm_has_passed,
        "stm_king_center": king_center,
    }


def move_class(board, move):
    if move is None:
        return "none"
    is_cap = board.is_capture(move)
    is_chk = False
    try:
        is_chk = board.gives_check(move)
    except Exception:
        pass
    is_castle = board.is_castling(move)
    is_promo = move.promotion is not None
    piece = board.piece_at(move.from_square)
    is_pawn = piece is not None and piece.piece_type == chess.PAWN
    is_king = piece is not None and piece.piece_type == chess.KING
    if is_promo:
        return "promotion"
    if is_cap and is_chk:
        return "capture_check"
    if is_cap:
        return "capture"
    if is_chk:
        return "check"
    if is_castle:
        return "castle"
    if is_pawn:
        return "pawn_push"
    if is_king:
        return "king_move"
    return "piece_move"


class UciError(Exception):
    pass


class RawUCI:
    """Minimal synchronous UCI client.  python-chess's SimpleEngine can
    deadlock if an engine emits an invalid `bestmove` (seen once with
    Patricia returning `a1a1`), so this client parses raw lines itself and
    raises a catchable exception instead."""

    def __init__(self, path, options=None):
        self.path = path
        self.proc = subprocess.Popen(
            [path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.name = os.path.basename(path)
        self.option_names = set()
        self.send("uci")
        while True:
            line = self.readline()
            if line.startswith("id name "):
                self.name = line[len("id name "):].strip()
            elif line.startswith("option name "):
                self.option_names.add(line.split()[2])
            if line == "uciok":
                break
        for k, v in (options or {}).items():
            if isinstance(v, bool):
                v = "true" if v else "false"
            self.send(f"setoption name {k} value {v}")
        self.send("isready")
        while self.readline() != "readyok":
            pass
        self.multipv = 1
        self.has_multipv = "MultiPV" in self.option_names

    def send(self, s):
        self.proc.stdin.write(s + "\n")
        self.proc.stdin.flush()

    def readline(self):
        line = self.proc.stdout.readline()
        if line == "":
            raise UciError("engine EOF")
        return line.strip()

    @staticmethod
    def _parse_score(tokens):
        if "score" not in tokens:
            return None, None
        i = tokens.index("score")
        try:
            if tokens[i + 1] == "cp":
                return int(tokens[i + 2]), False
            if tokens[i + 1] == "mate":
                m = int(tokens[i + 2])
                return (10000 if m > 0 else -10000), True
        except Exception:
            pass
        return None, None

    @staticmethod
    def _parse_info(line):
        toks = line.split()
        if len(toks) < 4 or toks[0] != "info":
            return None
        d = {}
        mp = 1
        if "multipv" in toks:
            try:
                mp = int(toks[toks.index("multipv") + 1])
            except Exception:
                mp = 1
        if "depth" in toks:
            try:
                d["depth"] = int(toks[toks.index("depth") + 1])
            except Exception:
                pass
        if "nodes" in toks:
            try:
                d["nodes"] = int(toks[toks.index("nodes") + 1])
            except Exception:
                pass
        cp, is_mate = RawUCI._parse_score(toks)
        if cp is not None:
            d["cp"] = cp
            d["mate"] = is_mate
        if "pv" in toks:
            try:
                pv_idx = toks.index("pv")
                d["pv"] = toks[pv_idx + 1]
            except Exception:
                pass
        if "wdl" in toks:
            try:
                wi = toks.index("wdl")
                w, dr, l = int(toks[wi + 1]), int(toks[wi + 2]), int(toks[wi + 3])
                d["wdl_exp"] = (w + 0.5 * dr) / 1000.0
            except Exception:
                pass
        if "cp" not in d and "mate" not in d and "nodes" not in d:
            return None
        return mp, d

    def analyse(self, board, depth=None, nodes=None, multipv=1):
        if self.has_multipv and multipv != self.multipv:
            self.send(f"setoption name MultiPV value {multipv}")
            self.multipv = multipv
        self.send(f"position fen {board.fen()}")
        if nodes is not None:
            self.send(f"go nodes {int(nodes)}")
        else:
            self.send(f"go depth {int(depth)}")
        infos = {}
        bestmove = None
        while True:
            line = self.readline()
            if line.startswith("info "):
                parsed = self._parse_info(line)
                if parsed is not None:
                    mp, d = parsed
                    # Keep the latest info line for each multipv. Only accept
                    # lines that have both a score and a pv as final rows.
                    if "cp" in d or "mate" in d:
                        if "pv" in d or mp not in infos:
                            infos[mp] = d
            elif line.startswith("bestmove"):
                toks = line.split()
                bestmove = toks[1] if len(toks) >= 2 else "0000"
                break
        if bestmove in (None, "0000"):
            raise UciError(f"invalid bestmove {bestmove!r}")
        try:
            mv = chess.Move.from_uci(bestmove)
        except Exception as ex:
            raise UciError(f"invalid bestmove {bestmove!r}: {ex}")
        if mv not in board.legal_moves:
            raise UciError(f"illegal bestmove {bestmove!r}")
        ordered = []
        for mp in sorted(infos):
            d = dict(infos[mp])
            d["move"] = bestmove if mp == 1 else d.get("pv")
            ordered.append(d)
        if not ordered:
            # No score info emitted (e.g. immediate mate): synthesize.
            ordered = [{"move": bestmove, "cp": 0, "mate": False, "depth": 0}]
        if len(ordered) < multipv:
            raise UciError(f"expected {multipv} PV rows, got {len(ordered)}")
        return ordered

    def close(self):
        try:
            if self.proc.poll() is None:
                self.send("quit")
                self.proc.wait(timeout=2)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


# Globals inside pool workers.
_WORK = {}


def _close_engines():
    for k in ("her", "sf", "pat"):
        e = _WORK.get(k)
        if e is not None:
            try:
                e.close()
            except Exception:
                pass
            _WORK[k] = None


def _start_engine(kind):
    """(Re)start one of her/sf/pat, based on globals."""
    old = _WORK.get(kind)
    if old is not None:
        try:
            old.close()
        except Exception:
            pass
    if kind == "her":
        _WORK[kind] = RawUCI(_WORK["engine_path"])
    elif kind == "sf":
        _WORK[kind] = RawUCI(_WORK["sf_path"],
                             {"Threads": 1, "Hash": 32, "UCI_ShowWDL": True})
    elif kind == "pat":
        _WORK[kind] = RawUCI(_WORK["pat_path"], {"Threads": 1, "Hash": 32})


def _init_worker(engine_path, sf_path, pat_path, depth, nodes, use_pat):
    # Make each engine low priority relative to the ongoing background rating
    # run, but not so low that the pool starves.
    try:
        os.nice(5)
    except Exception:
        pass
    _WORK.update({"engine_path": engine_path, "sf_path": sf_path,
                  "pat_path": pat_path, "depth": depth, "nodes": nodes,
                  "use_pat": use_pat and bool(pat_path) and os.path.exists(pat_path or "")})
    _start_engine("her")
    _start_engine("sf")
    if _WORK["use_pat"]:
        _start_engine("pat")
    else:
        _WORK["pat"] = None
    atexit.register(_close_engines)


def _oracle_eval(eng, board, root_color, depth, her_move, multipv=1, want_wdl=False):
    """Analyze root (optionally MultiPV) and, unless H chose oracle's best
    move, analyze the position after H's move. Returns a dict."""
    infos = eng.analyse(board, depth=depth, multipv=multipv)
    best_info = infos[0]
    best_move = best_info["move"]
    # Raw UCI score is from side to move (= root_color) POV.
    best_cp = int(best_info.get("cp", 0))
    gap = None
    if len(infos) >= 2 and infos[1].get("cp") is not None:
        gap = best_cp - int(infos[1]["cp"])
    wdl_best = None
    if want_wdl:
        wdl_best = best_info.get("wdl_exp")

    out = {
        "best_move": best_move,
        "best_cp": best_cp,
        "best_depth": best_info.get("depth"),
        "gap": gap,
        "root_mate": bool(best_info.get("mate")),
        "match": best_move == her_move,
    }
    if want_wdl:
        out["wdl_best"] = wdl_best

    if best_move == her_move:
        out.update({"played_cp": best_cp, "cp_loss": 0, "after_mate": False})
        if want_wdl:
            out["wdl_played"] = wdl_best
            out["wdl_loss_pp"] = 0.0 if wdl_best is not None else None
        return out

    b2 = board.copy(stack=False)
    b2.push(chess.Move.from_uci(her_move))
    after_infos = eng.analyse(b2, depth=depth, multipv=1)
    after = after_infos[0]
    # Raw score is now from the opponent's POV; negate for root_color POV.
    played_cp = -int(after.get("cp", 0))
    loss = max(0, best_cp - played_cp)
    out.update({
        "played_cp": played_cp,
        "cp_loss_raw": loss,
        "cp_loss": min(loss, 1000),
        "after_mate": bool(after.get("mate")),
    })
    if want_wdl:
        wdl_after_opp = after.get("wdl_exp")
        wdl_played = (1.0 - wdl_after_opp) if wdl_after_opp is not None else None
        out["wdl_played"] = wdl_played
        if wdl_best is not None and wdl_played is not None:
            out["wdl_loss_pp"] = max(0.0, (wdl_best - wdl_played) * 100.0)
        else:
            out["wdl_loss_pp"] = None
    return out


def _process_chunk(chunk):
    depth = _WORK["depth"]
    nodes = _WORK["nodes"]
    use_pat = _WORK["use_pat"]
    results = []
    for pos in chunk:
        r = dict(pos)
        board = chess.Board(pos["fen"])
        root_color = board.turn
        feat = static_features(pos["fen"])
        r["features"] = feat

        # Heracles 3.2 move at fixed node budget.
        t0 = time.time()
        try:
            hinfo = _WORK["her"].analyse(board, nodes=nodes, multipv=1)[0]
            hm = chess.Move.from_uci(hinfo["move"])
            hdepth = hinfo.get("depth")
            hnodes = hinfo.get("nodes")
            hscore = int(hinfo.get("cp", 0))
        except Exception as ex:
            # Restart the engine in case it got into a bad state.
            try:
                _start_engine("her")
            except Exception:
                pass
            r["error"] = f"heracles: {ex}"
            results.append(r)
            continue
        r["her_move"] = hm.uci()
        r["her_depth"] = hdepth
        r["her_nodes"] = hnodes
        r["her_score"] = hscore
        r["her_time_s"] = time.time() - t0
        r["her_move_class"] = move_class(board, hm)

        # Stockfish oracle (MultiPV=2 for gap/sharpness).
        try:
            sfres = _oracle_eval(_WORK["sf"], board, root_color, depth, hinfo["move"],
                                 multipv=2, want_wdl=True)
        except Exception as ex:
            try:
                _start_engine("sf")
            except Exception:
                pass
            r["error"] = f"stockfish: {ex}"
            results.append(r)
            continue
        r["sf"] = sfres
        r["sf_best_class"] = move_class(board, chess.Move.from_uci(sfres["best_move"]))

        # Patricia cross-check oracle (MultiPV=1).
        if use_pat:
            try:
                patres = _oracle_eval(_WORK["pat"], board, root_color, depth,
                                      hinfo["move"], multipv=1, want_wdl=False)
                r["pat"] = patres
                r["pat_best_class"] = move_class(
                    board, chess.Move.from_uci(patres["best_move"]))
            except Exception as ex:
                try:
                    _start_engine("pat")
                except Exception:
                    pass
                r["pat_error"] = str(ex)

        results.append(r)
    return results


def bootstrap_ci(vals, n_boot=400, seed=1):
    vals = np.asarray(vals, dtype=float)
    if len(vals) == 0:
        return (float("nan"), float("nan"))
    if len(vals) == 1:
        return (float(vals[0]), float(vals[0]))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(vals), size=(n_boot, len(vals)))
    means = vals[idx].mean(axis=1)
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def summarize_group(rows):
    n = len(rows)
    sf_cp = [r["sf"]["cp_loss"] for r in rows if "sf" in r]
    sf_wdl = [r["sf"]["wdl_loss_pp"] for r in rows
              if "sf" in r and r["sf"].get("wdl_loss_pp") is not None]
    pat_cp = [r["pat"]["cp_loss"] for r in rows if "pat" in r]
    match_sf = [1.0 if r["sf"]["match"] else 0.0 for r in rows if "sf" in r]
    match_pat = [1.0 if r["pat"]["match"] else 0.0 for r in rows if "pat" in r]
    cp_loss_100 = [1.0 if r["sf"]["cp_loss"] >= 100 else 0.0
                   for r in rows if "sf" in r]
    cp_loss_300 = [1.0 if r["sf"]["cp_loss"] >= 300 else 0.0
                   for r in rows if "sf" in r]
    d = {
        "n": n,
        "sf_mean_cpl": float(np.mean(sf_cp)) if sf_cp else None,
        "sf_mean_cpl_ci": bootstrap_ci(sf_cp) if sf_cp else None,
        "sf_median_cpl": float(np.median(sf_cp)) if sf_cp else None,
        "sf_p90_cpl": float(np.percentile(sf_cp, 90)) if sf_cp else None,
        "sf_blunder100_pct": 100.0 * float(np.mean(cp_loss_100)) if sf_cp else None,
        "sf_blunder300_pct": 100.0 * float(np.mean(cp_loss_300)) if sf_cp else None,
        "sf_match_pct": 100.0 * float(np.mean(match_sf)) if match_sf else None,
        "sf_wdl_loss_pp": float(np.mean(sf_wdl)) if sf_wdl else None,
        "pat_mean_cpl": float(np.mean(pat_cp)) if pat_cp else None,
        "pat_mean_cpl_ci": bootstrap_ci(pat_cp) if pat_cp else None,
        "pat_median_cpl": float(np.median(pat_cp)) if pat_cp else None,
        "pat_blunder100_pct": (100.0 * float(np.mean(
            [1.0 if r["pat"]["cp_loss"] >= 100 else 0.0 for r in rows if "pat" in r]))
            if pat_cp else None),
        "pat_match_pct": 100.0 * float(np.mean(match_pat)) if match_pat else None,
    }
    return d


def tag_sets(rows):
    """Return mapping tag -> function selecting rows; tags may overlap."""
    tags = {}

    tags["phase:early_full_material"] = lambda r: r["features"]["phase_bucket"] == "early_full_material"
    tags["phase:middlegame"] = lambda r: r["features"]["phase_bucket"] == "middlegame"
    tags["phase:endgame"] = lambda r: r["features"]["phase_bucket"] == "endgame"

    tags["material:stm_up"] = lambda r: r["features"]["material_diff_stm"] >= 1
    tags["material:equal"] = lambda r: r["features"]["material_diff_stm"] == 0
    tags["material:stm_down"] = lambda r: r["features"]["material_diff_stm"] <= -1

    tags["tactics:in_check"] = lambda r: r["features"]["in_check"]
    tags["tactics:winning_capture"] = lambda r: r["features"]["win_capture"]
    tags["tactics:any_capture"] = lambda r: r["features"]["any_capture"]
    tags["tactics:any_checking_move"] = lambda r: r["features"]["any_check"]
    tags["tactics:forced_or_tactic"] = lambda r: (r["features"]["in_check"]
                                                  or r["features"]["win_capture"])
    tags["tactics:quiet_no_captures"] = lambda r: not r["features"]["any_capture"]

    tags["pawn:stm_has_passed"] = lambda r: r["features"]["stm_has_passed"]
    tags["king:stm_king_center"] = lambda r: r["features"]["stm_king_center"]

    def sf_gap(r):
        if "sf" not in r:
            return None
        return r["sf"].get("gap")
    tags["oracle_sharp:only_move_gap>=100"] = lambda r: (sf_gap(r) is not None and sf_gap(r) >= 100)
    tags["oracle_sharp:medium_25-99"] = lambda r: (sf_gap(r) is not None and 25 <= sf_gap(r) < 100)
    tags["oracle_sharp:wide_gap<25"] = lambda r: (sf_gap(r) is not None and sf_gap(r) < 25)

    def sf_cp_root(r):
        return r["sf"]["best_cp"] if "sf" in r else None
    tags["eval:stm_ahead(>=100)"] = lambda r: (sf_cp_root(r) is not None and sf_cp_root(r) >= 100)
    tags["eval:balanced(-99..99)"] = lambda r: (sf_cp_root(r) is not None and -99 <= sf_cp_root(r) <= 99)
    tags["eval:stm_behind(<=-100)"] = lambda r: (sf_cp_root(r) is not None and sf_cp_root(r) <= -100)

    for cls in ["capture", "capture_check", "check", "pawn_push", "piece_move",
                "king_move", "castle", "promotion"]:
        key = f"oracle_best:{cls}"
        tags[key] = (lambda c: (lambda r: r.get("sf_best_class") == c))(cls)

    # Heracles's own move-choice tendencies are reported separately; these
    # tags condition loss on what kind of move the oracle wanted.
    return tags


def fmt_int(x):
    return "—" if x is None else f"{x:.0f}"


def fmt1(x):
    return "—" if x is None else f"{x:.1f}"


def make_markdown(metadata, overall, category_rows, tag_rows, move_style,
                  oracle_agreement):
    L = []
    L.append(f"# {metadata['engine_name']} — Oracle Move-Loss Analysis")
    L.append("")
    L.append(f"- Engine: **{metadata.get('engine_name', 'unknown')}** (`{metadata['engine']}`)")
    L.append(f"- Heracles budget: **{metadata['nodes']:,} nodes/move**")
    L.append(f"- Oracles: **{metadata.get('sf_name', 'Stockfish')}** "
             f"(depth {metadata['depth']}, MultiPV=2 root + WDL), "
             f"**{metadata.get('pat_name', 'Patricia')}** (depth {metadata['depth']})")
    L.append(f"- Sample: **{metadata['n_positions']} positions** "
             f"({metadata['sample_per_cat']} per dataset category + {metadata['opening_n']} 6-ply openings), "
             f"seed {metadata['seed']}")
    L.append("- Loss: `max(0, oracle_best_cp - oracle_after_H_move_cp)` from side-to-move POV, "
             "capped at 1000 cp; exact oracle best move = 0. "
             "Lower is better. 95% CIs are 400-resample bootstraps.")
    L.append("")
    L.append("## Overall")
    L.append("")
    L.append("| Oracle | Mean CPL (95% CI) | Median | p90 | ≥100cp blunder | ≥300cp blunder | Best-move match |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    L.append(f"| Stockfish | {fmt1(overall['sf_mean_cpl'])} "
             f"({fmt1(overall['sf_mean_cpl_ci'][0])}–{fmt1(overall['sf_mean_cpl_ci'][1])}) | "
             f"{fmt1(overall['sf_median_cpl'])} | {fmt1(overall['sf_p90_cpl'])} | "
             f"{fmt1(overall['sf_blunder100_pct'])}% | {fmt1(overall['sf_blunder300_pct'])}% | "
             f"{fmt1(overall['sf_match_pct'])}% |")
    if overall.get("pat_mean_cpl") is not None:
        L.append(f"| Patricia | {fmt1(overall['pat_mean_cpl'])} "
                 f"({fmt1(overall['pat_mean_cpl_ci'][0])}–{fmt1(overall['pat_mean_cpl_ci'][1])}) | "
                 f"{fmt1(overall['pat_median_cpl'])} | — | "
                 f"{fmt1(overall['pat_blunder100_pct'])}% | — | "
                 f"{fmt1(overall['pat_match_pct'])}% |")
    L.append("")
    if overall.get("sf_wdl_loss_pp") is not None:
        L.append(f"- Stockfish WDL expected-score loss: **{overall['sf_wdl_loss_pp']:.3f} percentage points/move**.")
        L.append("")
    L.append("## By Position Category (dataset labels)")
    L.append("")
    L.append("| Category | n | SF mean CPL (95% CI) | SF median | SF ≥100cp | SF match | Pat mean CPL | Pat ≥100cp |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for cat, s in category_rows:
        L.append(f"| {cat} | {s['n']} | "
                 f"{fmt1(s['sf_mean_cpl'])} ({fmt1(s['sf_mean_cpl_ci'][0])}–{fmt1(s['sf_mean_cpl_ci'][1])}) | "
                 f"{fmt1(s['sf_median_cpl'])} | {fmt1(s['sf_blunder100_pct'])}% | "
                 f"{fmt1(s['sf_match_pct'])}% | {fmt1(s['pat_mean_cpl'])} | "
                 f"{fmt1(s['pat_blunder100_pct'])}% |")
    L.append("")
    L.append("## Derived Position Tags (overlapping)")
    L.append("")
    L.append("| Tag | n | SF mean CPL (95% CI) | SF median | SF ≥100cp | SF ≥300cp | SF match | Pat mean CPL |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for tag, s in tag_rows:
        L.append(f"| {tag} | {s['n']} | "
                 f"{fmt1(s['sf_mean_cpl'])} ({fmt1(s['sf_mean_cpl_ci'][0])}–{fmt1(s['sf_mean_cpl_ci'][1])}) | "
                 f"{fmt1(s['sf_median_cpl'])} | {fmt1(s['sf_blunder100_pct'])}% | "
                 f"{fmt1(s['sf_blunder300_pct'])}% | {fmt1(s['sf_match_pct'])}% | "
                 f"{fmt1(s['pat_mean_cpl'])} |")
    L.append("")
    L.append("## Heracles Move-Choice Style")
    L.append("")
    L.append("| Move class chosen by Heracles | Count | Share | Stockfish best move same class |")
    L.append("|---|---:|---:|---:|")
    for cls, cnt, share, sfshare in move_style:
        L.append(f"| {cls} | {cnt} | {share:.1f}% | {sfshare:.1f}% |")
    L.append("")
    if oracle_agreement:
        L.append("## Oracle Agreement")
        L.append("")
        L.append(f"- SF best move == Patricia best move: **{oracle_agreement['best_agree_pct']:.1f}%**")
        L.append(f"- Pearson r(SF CPL, Patricia CPL): **{oracle_agreement['pearson_r']:.3f}**")
        L.append(f"- Mean CPL SF {fmt1(oracle_agreement['sf_mean'])} vs Patricia {fmt1(oracle_agreement['pat_mean'])}")
        L.append("")
    return "\n".join(L) + "\n"


def main():
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=DEFAULT_ENGINE)
    ap.add_argument("--sf", default=DEFAULT_SF)
    ap.add_argument("--patricia", default=DEFAULT_PAT)
    ap.add_argument("--no-patricia", action="store_true")
    ap.add_argument("--epd", default=DEFAULT_EPD)
    ap.add_argument("--cat", default=DEFAULT_CAT)
    ap.add_argument("--openings", default=DEFAULT_OPENINGS)
    ap.add_argument("--sample-per-cat", type=int, default=150)
    ap.add_argument("--opening-n", type=int, default=150)
    ap.add_argument("--nodes", type=int, default=100000)
    ap.add_argument("--depth", type=int, default=16)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20261216)
    ap.add_argument("--out-dir", default=os.path.join(HERE, "../build/style_analysis"))
    ap.add_argument("--chunk", type=int, default=20)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    t0 = time.time()
    print(f"Sampling {args.sample_per_cat}/cat + {args.opening_n} openings ...",
          flush=True)
    positions = sample_positions(args.epd, args.cat, args.openings,
                                 args.sample_per_cat, args.opening_n, args.seed)
    print(f"Sampled {len(positions)} positions in {time.time()-t0:.1f}s",
          flush=True)
    with open(os.path.join(args.out_dir, "positions.json"), "w") as f:
        json.dump(positions, f)

    # Identify engine names quickly by launching one process in parent.
    def engine_name(path):
        try:
            e = RawUCI(path)
            name = e.name
            e.close()
            return name
        except Exception:
            return os.path.basename(path)

    metadata = {
        "engine": args.engine,
        "engine_name": engine_name(args.engine),
        "sf": args.sf,
        "sf_name": engine_name(args.sf),
        "pat": None if args.no_patricia else args.patricia,
        "pat_name": None if args.no_patricia else engine_name(args.patricia),
        "nodes": args.nodes,
        "depth": args.depth,
        "workers": args.workers,
        "seed": args.seed,
        "sample_per_cat": args.sample_per_cat,
        "opening_n": args.opening_n,
        "n_positions": len(positions),
    }
    len(positions)
    print(f"Engines: {metadata['engine_name']} / {metadata['sf_name']} / {metadata['pat_name']}",
          flush=True)

    # Group positions into chunks.
    chunks = [positions[i:i + args.chunk]
              for i in range(0, len(positions), args.chunk)]
    results = []
    partial_path = os.path.join(args.out_dir, "results.jsonl")
    partial_f = open(partial_path, "w")
    ctx = mp.get_context("spawn" if os.name == "nt" else "fork")
    with ctx.Pool(processes=args.workers, initializer=_init_worker,
                  initargs=(args.engine, args.sf, args.patricia, args.depth,
                            args.nodes, not args.no_patricia)) as pool:
        done = 0
        for chunk_res in pool.imap_unordered(_process_chunk, chunks):
            results.extend(chunk_res)
            for rr in chunk_res:
                partial_f.write(json.dumps(rr) + "\n")
            partial_f.flush()
            done += len(chunk_res)
            if done % 100 < len(chunk_res) or done == len(positions):
                elapsed = time.time() - t0
                rate = done / max(elapsed, 1e-9)
                eta = (len(positions) - done) / max(rate, 1e-9)
                print(f"  {done}/{len(positions)} positions "
                      f"({elapsed:.0f}s elapsed, ~{eta:.0f}s left)", flush=True)
    partial_f.close()

    results.sort(key=lambda r: (r.get("category", ""), r.get("fen", "")))
    with open(os.path.join(args.out_dir, "results.json"), "w") as f:
        json.dump(results, f, indent=1)

    valid = [r for r in results if "sf" in r]
    if not valid:
        detail = next((r["error"] for r in results if "error" in r), "no positions sampled")
        raise SystemExit(f"No valid oracle results: {detail}")
    overall = summarize_group(valid)

    category_rows = []
    for cat in CATEGORIES + ["opening_6ply"]:
        rows = [r for r in valid if r.get("category") == cat]
        if rows:
            category_rows.append((cat, summarize_group(rows)))

    tag_defs = tag_sets(valid)
    tag_rows = []
    for tag, fn in tag_defs.items():
        rows = [r for r in valid if fn(r)]
        if len(rows) >= 25:
            tag_rows.append((tag, summarize_group(rows)))
    tag_rows.sort(key=lambda kv: (kv[1]["sf_mean_cpl"] is None,
                                  -(kv[1]["sf_mean_cpl"] or 0)))

    # Move-choice style: Heracles's selected move class and how often it
    # agrees with the oracle's preferred class.
    move_classes = ["capture", "capture_check", "check", "pawn_push",
                    "piece_move", "king_move", "castle", "promotion"]
    move_style = []
    for cls in move_classes:
        rows = [r for r in valid if r.get("her_move_class") == cls]
        cnt = len(rows)
        share = 100.0 * cnt / max(len(valid), 1)
        sf_same = (100.0 * sum(1 for r in rows if r.get("sf_best_class") == cls)
                   / cnt) if cnt else 0.0
        move_style.append((cls, cnt, share, sf_same))

    # Oracle agreement.
    pat_valid = [r for r in valid if "pat" in r]
    oracle_agreement = None
    if pat_valid:
        best_agree = 100.0 * sum(1 for r in pat_valid
                                if r["sf"]["best_move"] == r["pat"]["best_move"]) / len(pat_valid)
        x = np.array([r["sf"]["cp_loss"] for r in pat_valid], dtype=float)
        y = np.array([r["pat"]["cp_loss"] for r in pat_valid], dtype=float)
        pear = float(np.corrcoef(x, y)[0, 1]) if len(x) > 2 else float("nan")
        oracle_agreement = {
            "best_agree_pct": best_agree,
            "pearson_r": pear,
            "sf_mean": float(x.mean()),
            "pat_mean": float(y.mean()),
        }

    summary = {
        "metadata": metadata,
        "overall": overall,
        "categories": dict(category_rows),
        "tags": dict(tag_rows),
        "move_style": [
            {"class": c, "count": n, "share_pct": s, "sf_best_same_class_pct": b}
            for c, n, s, b in move_style
        ],
        "oracle_agreement": oracle_agreement,
    }
    with open(os.path.join(args.out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    md = make_markdown(metadata, overall, category_rows, tag_rows,
                       move_style, oracle_agreement)
    with open(os.path.join(args.out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print("\n" + md)
    print(f"Done in {time.time()-t0:.1f}s; wrote {args.out_dir}", flush=True)


if __name__ == "__main__":
    main()
