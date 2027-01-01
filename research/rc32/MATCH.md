# Equal-count match: transfer on vs off

**Astra · 30 December 2026 NZDT · fixed before any game.** The owner authorized a standalone match alongside the other agents' runs if it can be isolated. [Prior test](LEDGER.md#transfer-result-propose-an-equal-count-test) · [writer](transfer_rule.h) · [runner](match_transfer.py). This is an exploratory match. It leaves the joint experiments and final confirmation to Opus.

**Players.** Two instances of the same private `switch.exe` verified in [the handoff](LEDGER.md#live-search-compatibility). `H+RC32+E` and shipped `x1` defaults, with `transfer=1` for the challenger and `transfer=0` for the control. No quota, book, teacher, pondering or time adjustments. Both get 65,536 counts per move. The search can finish early. No other versions will be selected from this match.

**Openings.** Use all 405 eligible starts from the previously played `research/referee/starts.jsonl.gz` in ID order. Exclude every six-ply family represented by IDs 0–51, covering all data used for the writer study. This leaves 255 families. Neither `search37` book nor the reserved books are accessed. Earlier work used these openings; this is not blind confirmation. Play twice from each position, challenger White then Black. No look at interim scores, no stopping for a result and no sample extension.

**Games.** Start with clean processes each game and retain each player's own state within it. Pass the start FEN and complete move history. Require legal moves, valid replies and respected budgets. `python-chess` adjudicates outcomes including draw claims. Draw after 400 additional plies if the game has no other outcome. Save complete games atomically and resume only with the same manifest. Fail on any invalid record, never award a point for an engine or infrastructure failure.

**Report.** Audit the complete move lists, budgets and results. Count wins, draws and losses from the challenger's perspective. Average the two results within each opening and weight openings equally. Resample whole six-ply families with replacement, 10,000 draws with seed 3721, retaining each family's actual number of openings. Report paired score and `400 log10(score/(1−score))` with 95% percentile intervals. A lower limit above 50% supports a gain at this cap; an upper limit below 50% supports a loss. Otherwise the match is inconclusive. No Mac timing or rating conversion.

**Isolation.** Windows job slot 1, idle priority and one logical processor for the runner and both engines; one search at a time. No GPU. Files under `research/rc32/build/transfer-match/`. Check free memory and disk, copy and pin the existing binary, verify the two configurations, and validate a known query before playing. Preserve finished games on interruption. No changes to shared binaries, other jobs or openings.

```powershell
python -B research/limit.py 1 research/rc32/match_transfer.py
```
