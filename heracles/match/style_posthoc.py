#!/usr/bin/env python3
"""Post-hoc deeper cuts on style_oracle results: eval calibration, move-class
error rates, oracle agreement by category, and illustrative blunder examples."""

import argparse
import json
import os
import sys
from collections import defaultdict

import chess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import style_oracle as SO  # noqa: E402


def mean(xs):
    return float(np.mean(xs)) if xs else None


def med(xs):
    return float(np.median(xs)) if xs else None


def main():
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(HERE, "style_v32_analysis/results.json"))
    ap.add_argument("--supp-results", default=os.path.join(HERE, "style_v32_supplement/results.json"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    rows = json.load(open(args.results))
    valid = [r for r in rows if "sf" in r]
    supp = []
    if args.supp_results and os.path.exists(args.supp_results):
        supp = [r for r in json.load(open(args.supp_results)) if "sf" in r]

    L = []
    # Mate / expected-score context.
    sf_best_mate = sum(1 for r in valid if r["sf"]["best_cp"] >= 9000)
    sf_best_mated = sum(1 for r in valid if r["sf"]["best_cp"] <= -9000)
    sf_played_mate = sum(1 for r in valid if r["sf"]["played_cp"] >= 9000)
    sf_played_allows = sum(1 for r in valid if r["sf"]["played_cp"] <= -9000)
    sf_nonmated_allows = sum(1 for r in valid
                             if r["sf"]["best_cp"] > -9000 and r["sf"]["played_cp"] <= -9000)
    L.append("## Mate / Practical-Score Context")
    L.append("")
    L.append(f"- Positions where SF root eval is a forced mate for side-to-move: **{sf_best_mate}** "
             f"({100*sf_best_mate/len(valid):.1f}%); side-to-move is already being mated: **{sf_best_mated}** "
             f"({100*sf_best_mated/len(valid):.1f}%).")
    L.append(f"- Heracles moves that deliver mate: **{sf_played_mate}**; moves that allow mate: "
             f"**{sf_played_allows}** (of which **{sf_nonmated_allows}** were from a SF root that was "
             f"not yet a forced mate, i.e. avoidable defensive collapses; "
             f"{sf_played_allows - sf_nonmated_allows} were already in a forced-mate loss).")
    L.append("- Mean Stockfish WDL expected-score loss: **{:.3f} pp/move**.".format(
        float(np.mean([r["sf"]["wdl_loss_pp"] for r in valid
                       if r["sf"].get("wdl_loss_pp") is not None]))))
    L.append("")

    L.append("## Evaluation Calibration (non-mate positions, Heracles score vs Stockfish best eval)")
    L.append("")
    L.append("Both scores are side-to-move POV centipawns; forced-mate scores are excluded. "
             "Positive bias = Heracles is more optimistic than Stockfish.")
    L.append("")
    L.append("| Group | n | Mean H score | Mean SF best | Mean bias (H-SF) | MAE | Median abs err | Pearson r |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    groups = [("ALL", valid)]
    cats = sorted(set(r["category"] for r in valid))
    for c in cats:
        groups.append((c, [r for r in valid if r["category"] == c]))
    for name, rs in groups:
        rs = [r for r in rs if abs(r["her_score"]) < 9000
              and abs(r["sf"]["best_cp"]) < 9000
              and abs(r["sf"]["played_cp"]) < 9000]
        if not rs:
            continue
        h = np.array([r["her_score"] for r in rs], dtype=float)
        s = np.array([r["sf"]["best_cp"] for r in rs], dtype=float)
        bias = h - s
        r_val = float(np.corrcoef(h, s)[0, 1]) if len(rs) > 2 else float("nan")
        L.append(f"| {name} | {len(rs)} | {h.mean():.1f} | {s.mean():.1f} | "
                 f"{bias.mean():+.1f} | {np.abs(bias).mean():.1f} | "
                 f"{np.median(np.abs(bias)):.1f} | {r_val:.3f} |")
    L.append("")

    L.append("## WDL Practical Loss by Category (Stockfish expected score)")
    L.append("")
    L.append("| Category | SF mean CPL | SF WDL loss pp | SF match-best |")
    L.append("|---|---:|---:|---:|")
    for c in cats:
        rs = [r for r in valid if r["category"] == c]
        s = SO.summarize_group(rs)
        L.append(f"| {c} | {s['sf_mean_cpl']:.1f} | "
                 f"{s['sf_wdl_loss_pp'] if s['sf_wdl_loss_pp'] is not None else float('nan'):.3f} | "
                 f"{s['sf_match_pct']:.1f}% |")
    L.append("")

    L.append("## Heracles Move-Class Error Profile")
    L.append("")
    L.append("| Heracles move class | n | H share | SF best same class share | SF mean CPL | SF ≥100cp | SF match-best |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for cls in ["capture", "capture_check", "check", "pawn_push",
                "piece_move", "king_move", "castle", "promotion"]:
        rs = [r for r in valid if r.get("her_move_class") == cls]
        if rs:
            s = SO.summarize_group(rs)
            sf_share = 100.0 * sum(1 for r in valid if r.get("sf_best_class") == cls) / len(valid)
            L.append(f"| {cls} | {s['n']} | {100.0*s['n']/len(valid):.1f}% | "
                     f"{sf_share:.1f}% | {s['sf_mean_cpl']:.1f} | "
                     f"{s['sf_blunder100_pct']:.1f}% | {s['sf_match_pct']:.1f}% |")
    L.append("")

    # Worst SF losses (exclude oracle root mate positions from headline but
    # still show them if present).
    L.append("## Worst Heracles Moves by Stockfish Loss")
    L.append("")
    L.append("| # | Category | SF loss | Pat loss | H move | SF best | H eval | SF eval | FEN |")
    L.append("|---:|---|---:|---:|---|---|---:|---:|---|")
    worst = sorted(valid, key=lambda r: -(r["sf"]["cp_loss"]))
    for i, r in enumerate(worst[:15], 1):
        patloss = r.get("pat", {}).get("cp_loss")
        pats = f"{patloss:.0f}" if patloss is not None else "—"
        L.append(f"| {i} | {r['category']} | {r['sf']['cp_loss']:.0f} | {pats} | "
                 f"{r['her_move']} | {r['sf']['best_move']} | {r['her_score']} | "
                 f"{r['sf']['best_cp']} | `{r['fen']}` |")
    L.append("")

    if supp:
        L.append("## Supplementary Forcing Positions")
        L.append("")
        L.append("| Type | n | SF mean CPL (95% CI) | SF median | SF ≥100cp | SF ≥300cp | SF match | Pat mean CPL |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for c in sorted(set(r["category"] for r in supp)):
            rs = [r for r in supp if r["category"] == c]
            s = SO.summarize_group(rs)
            L.append(f"| {c} | {s['n']} | {s['sf_mean_cpl']:.1f} "
                     f"({s['sf_mean_cpl_ci'][0]:.1f}–{s['sf_mean_cpl_ci'][1]:.1f}) | "
                     f"{s['sf_median_cpl']:.1f} | {s['sf_blunder100_pct']:.1f}% | "
                     f"{s['sf_blunder300_pct']:.1f}% | {s['sf_match_pct']:.1f}% | "
                     f"{s['pat_mean_cpl']:.1f} |")
        L.append("")
        L.append("### Worst Supplementary Moves")
        L.append("")
        L.append("| # | Type | SF loss | Pat loss | H move | SF best | FEN |")
        L.append("|---:|---|---:|---:|---|---|---|")
        for i, r in enumerate(sorted(supp, key=lambda r: -(r["sf"]["cp_loss"]))[:12], 1):
            patloss = r.get("pat", {}).get("cp_loss")
            pats = f"{patloss:.0f}" if patloss is not None else "—"
            L.append(f"| {i} | {r['category']} | {r['sf']['cp_loss']:.0f} | {pats} | "
                     f"{r['her_move']} | {r['sf']['best_move']} | `{r['fen']}` |")
        L.append("")

    out = "\n".join(L) + "\n"
    print(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)


if __name__ == "__main__":
    main()
