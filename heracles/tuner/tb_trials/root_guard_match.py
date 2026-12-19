#!/usr/bin/env python3
"""Replay self-play endgames with a host-only Syzygy move guard."""

import argparse
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path

import chess
import chess.engine
import chess.syzygy

from audit_vs_syzygy import ENGINE, TB_PATH, all_move_outcomes, child_wdl_board, norm_wdl


def starts_by_game(rows, tb, critical):
    """Use one position per source game; keep its real halfmove clock."""
    starts = {}
    seen = set()
    for row in rows:
        if row["game"] in starts:
            continue
        board = chess.Board(row["fen"])
        key = tuple(board.fen().split()[:4])
        if key in seen or board.castling_rights or board.is_game_over(claim_draw=True):
            continue
        if critical:
            outcomes = all_move_outcomes(tb, board)
            best = max(outcomes.values())
            n_best = sum(value == best for value in outcomes.values())
            if n_best > 2 or n_best == len(outcomes):
                continue
        seen.add(key)
        starts[row["game"]] = row["fen"]
    return starts


def material(board):
    return chess.syzygy.normalize_tablename(chess.syzygy.calc_key(board))


def guard_move(tb, board, move, scope, four_piece):
    pieces = chess.popcount(board.occupied)
    if board.castling_rights or pieces > scope:
        return move, None
    # The 3-piece arm targets Heracles' existing KPK bitbase only.
    if scope == 3 and not board.pawns:
        return move, None
    if pieces == 4 and scope == 4 and four_piece and material(board) not in four_piece:
        return move, None

    parent = norm_wdl(tb.probe_wdl(board))
    if parent == -1:
        return move, None
    played = -norm_wdl(child_wdl_board(tb, board, move))
    if played == parent:
        return move, None

    outcomes = all_move_outcomes(tb, board)
    if max(outcomes.values()) != parent:
        raise ValueError(f"Parent and child WDL disagree at {board.fen()}")
    candidates = [m for m in board.legal_moves if outcomes[m.uci()] == parent]
    # Prefer a capture or pawn move over another reversible move when tied.
    # WDL cannot rank winning moves by conversion speed.
    replacement = min(candidates, key=lambda m: (not board.is_zeroing(m), m.uci()))
    return replacement, {
        "fen": board.fen(), "material": material(board), "best_outcome": parent,
        "engine_outcome": played, "engine_move": move.uci(),
        "replacement": replacement.uci(), "n_best": len(candidates),
    }


def replay(fen, engines, limit, tb, scope, guarded_color, max_plies, four_piece=()):
    board = chess.Board(fen)
    game = object()
    changes = []
    for ply in range(max_plies + 1):
        outcome = board.outcome(claim_draw=True)
        if outcome or ply == max_plies:
            return {
                "result": outcome.result() if outcome else "*",
                "termination": outcome.termination.name if outcome else "PLY_CAP",
                "plies": ply,
                "changes": changes,
            }
        move = engines[board.turn].play(board, limit, game=game).move
        if move not in board.legal_moves:
            raise ValueError(f"Illegal engine move {move} at {board.fen()}")
        if board.turn == guarded_color:
            move, change = guard_move(tb, board, move, scope, four_piece)
            if change:
                changes.append(change)
        board.push(move)


def score(result, color):
    if result == "1/2-1/2":
        return 0.5
    return float(result == ("1-0" if color == chess.WHITE else "0-1"))


def summarize(rows, scope):
    results = Counter()
    changes = Counter()
    improved = worsened = missing = touched = 0
    points = 0.0
    for row in rows:
        control = row["baseline"]["result"]
        for label, color in (("white", chess.WHITE), ("black", chess.BLACK)):
            trial = row[str(scope)][label]
            result = trial["result"]
            results["capped" if result == "*" else
                    {0.0: "loss", 0.5: "draw", 1.0: "win"}[score(result, color)]] += 1
            touched += bool(trial["changes"])
            changes.update(change["material"] for change in trial["changes"])
            if "*" in (control, result):
                missing += 1
                continue
            delta = score(result, color) - score(control, color)
            improved += delta > 0
            worsened += delta < 0
            points += delta
    return {
        "results": dict(results), "arms_with_change": touched,
        "moves_changed_by_material": dict(changes), "improved": improved,
        "worsened": worsened, "comparisons_with_cap": missing, "net_points": points,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path,
                        help="JSON from collect_selfplay_positions.py")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--engine", default=Path(ENGINE), type=Path)
    parser.add_argument("--tables", default=Path(TB_PATH), type=Path)
    parser.add_argument("--cohort", choices=("entry", "critical"), default="entry")
    parser.add_argument("--scopes", nargs="+", type=int, choices=(3, 4, 5), default=[3, 4, 5])
    parser.add_argument("--four-piece", nargs="+", choices=("KRvKB", "KRvKN"),
                        help="Restrict the 4-piece arm to these pawnless tables plus 3-piece play")
    parser.add_argument("--nodes", type=int, default=1200)
    parser.add_argument("--max-plies", type=int, default=220)
    parser.add_argument("--limit", type=int, help="Use only the first N selected starts")
    args = parser.parse_args()
    if min(args.nodes, args.max_plies) < 1 or (args.limit is not None and args.limit < 1):
        parser.error("nodes, max-plies and limit must be positive")
    input_data = args.input.read_bytes()
    rows = []
    with ExitStack() as resources:
        tb = resources.enter_context(chess.syzygy.open_tablebase(
            str(args.tables), load_dtz=False,
        ))
        engines = {}
        for color in chess.COLORS:
            engine = chess.engine.SimpleEngine.popen_uci(str(args.engine.resolve()))
            resources.callback(engine.quit)
            engines[color] = engine

        starts = starts_by_game(json.loads(input_data)["rows"], tb, args.cohort == "critical")
        if not starts:
            parser.error("no eligible starting positions")
        limit = chess.engine.Limit(nodes=args.nodes)
        for game, fen in list(starts.items())[:args.limit]:
            row = {
                "game": game, "fen": fen,
                "baseline": replay(fen, engines, limit, tb, 0, None, args.max_plies),
            }
            for scope in args.scopes:
                row[str(scope)] = {
                    label: replay(fen, engines, limit, tb, scope, color, args.max_plies,
                                  args.four_piece)
                    for label, color in (("white", chess.WHITE), ("black", chess.BLACK))
                }
            rows.append(row)
            if len(rows) % 20 == 0:
                print(f"Replayed {len(rows)} starts", flush=True)

    summary = {str(scope): summarize(rows, scope) for scope in args.scopes}
    result = {
        "args": {key: str(value) if isinstance(value, Path) else value
                 for key, value in vars(args).items()},
        "input_sha256": sha256(input_data).hexdigest(),
        "engine_sha256": sha256(args.engine.read_bytes()).hexdigest(),
        "summary": summary, "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{len(rows)} {args.cohort} starts:\n{json.dumps(summary, indent=2)}")


if __name__ == "__main__":
    main()
