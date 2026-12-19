# Syzygy trial harness (host-side, no Mac Plus changes)

Quick diagnostic to see whether exact 3–5-man Syzygy WDL knowledge exposes
useful endgame errors in Heracles 3.2.

## Files

- `audit_vs_syzygy.py` — sample random legal 4–5-man positions per material
  class, probe exact WDL with `python-chess`, compare against host
  `heracles_uci` static eval and fixed-depth search, and check whether the
  chosen move preserves the exact WDL outcome.
- `collect_selfplay_positions.py` — collect <=5-man positions reached in
  Heracles host self-play (default 1200 nodes/move), labelled by Syzygy WDL.
- `audit_list.py` — run the same audit over a saved list of FENs.
- `root_guard_match.py` — paired endgame continuations with a host-only WDL
  move guard, compared with unmodified Heracles at the same node limit.
- `results/` — position lists, audit results, and paired continuation results.

Requires python-chess (tested with `chess` 1.11.2 in
`/home/corban/chessmaster/.venv/bin/python3`) and the Chessmaster project's
shared 3–5-piece WDL files at `/home/corban/syzygy/3-4-5-wdl`. Build the
host engine with `make -C heracles/engine` from the repo root.

## Commands

```bash
cd heracles/tuner/tb_trials
./audit_vs_syzygy.py --per-class 20 --depth 6 --seed 2 --out results/audit_p20_d6_seed2.json
./collect_selfplay_positions.py --games 200 --nodes 1200 --seed 4 --out results/selfplay_g200_n1200.json
./audit_list.py --input results/selfplay_g200_n1200.json --depth 6 --out results/audit_selfplay_g200_d6.json
```

## First-trial results

Random 4–5-man positions (20 per material class, 140 classes = 2800):

| Metric | Depth 6 | Depth 8 |
|---|---:|---:|
| WDL-optimal chosen move | 98.9% | 99.1% |
| Critical (`n_opt <= 2`, `n_legal > n_opt`) | 93.7% (316) | 94.3% (316) |
| Unique-move (`n_opt == 1`, `n_legal >= 3`) | 94.1% (222) | 94.1% (222) |
| Draw-only move | 94.7% (95) | 94.7% (95) |
| Static eval sign correct (decisive) | 96.7% | 96.7% |
| Search score sign correct (decisive) | 100.0% | 100.0% |

Draws had mean `|eval| = 101`; 119/709 (16.8%) had `|eval| > 150`.

Heracles self-play (200 games at 1200 nodes/move -> 2131 unique <=5-man positions
across 84 games; 22 games contained critical positions):

| Metric | Depth 6 | Depth 8 |
|---|---:|---:|
| WDL-optimal chosen move | 99.4% | 99.2% |
| Critical (`n_opt <= 2`, `n_legal > n_opt`) | 84.5% (58) | 77.6% (58) |
| Unique-move (`n_opt == 1`, `n_legal >= 3`) | 83.3% (36) | 69.4% (36) |
| Draw-only move | 78.9% (19) | 68.4% (19) |
| Static eval sign correct (decisive) | 99.6% | 99.6% |
| Search score sign correct (decisive) | 100.0% | 100.0% |

Error rows at depth 6 spanned 5 distinct games out of 84 games that reached
<=5-man; critical-position errors spanned 4 distinct games.

## Interpretation (as of first trials)

- Current search is already very strong on random <=5-man positions by WDL
  outcome (about 99% overall; static eval is already 96.7% sign-accurate on
  random decisive positions and 99.6% on self-play positions).
- Errors concentrate in **narrow-choice / conversion positions**: roughly
  6% of critical random positions and 15–22% of critical self-play positions
  are non-optimal by exact WDL. More depth does not monotonically fix this
  (some errors are horizon/search-instability artifacts; e.g. K vs KP at
  depth 7 chooses a losing king move while depth 6 holds the draw).
- Therefore a naive "retrain NNUE static eval on WDL labels" is not obviously
  the highest-leverage first step: some observed failures happen even where
  static eval is already exact. The promising target is **tablebase-aware
  endgame evaluation/cutoff or a learned endgame move policy**, validated on
  critical WDL-optimal move accuracy.
- Shipping raw tables is still not viable for full 3–5-man (especially 5-man,
  ~395 MB). Some individual 4-man tables are 10–30 KB, but 4-man errors were
  rare in random sampling (2/600). 5-man classes dominate the observed errors
  and their individual tables are 10–20 MB.
- If we continue, first build a compact distillation experiment (WDL-labelled
  endgame extra data -> low-phase NNUE/output residual or small policy) and
  test critical-move accuracy + host self-play Elo before downloading the rest
  of the 6-man set (~68 GiB total per project docs).

## Paired continuation pilot

For each starting FEN, run one unmodified continuation and two guarded ones
(guard plays White, then Black). The guard keeps Heracles' move if it preserves
the Syzygy WDL result; otherwise it substitutes a preserving move, preferring
a pawn move or capture if tied. Test KPK alone, all positions with up to four
pieces, and all positions with up to five. Both players use the same fixed
node budget. Results come from played-out games, with draw claims enabled and
no tablebase adjudication. Replays preserve the starting FEN's halfmove clock
and pass the replayed move history to Heracles; history before that FEN is
unavailable. WDL probes still assume clock zero. There is no DTZ tie-break.

Each entry is the first tablebase FEN from a different self-play game, with
equivalent start positions deduplicated. The original 200 openings produced
84 starts. The remaining 100 openings were held out in the same seeded
shuffle and produced 37 starts. The 22 critical starts come from the original
games at their first narrow choice (one or two preserving moves with at least
one worse move); they are a stress test, so keep their results separate.

| Starts | Nodes/move | KPK | Up to 4 pieces | Up to 5 pieces |
|---|---:|---:|---:|---:|
| Original entry (84) | 1,200 | +0.5 (1) | +0.5 (1) | +2.5 (5) |
| Original entry (84) | 4,800 | 0 (0) | +1.0 (2) | +1.5 (3) |
| Held-out entry (37) | 1,200 | 0 (0) | +0.5 (1) | +1.5 (3) |
| Held-out entry (37) | 4,800 | 0 (0) | 0 (0) | +1.0 (2) |
| Original critical (22) | 1,200 | +0.5 (1) | +1.0 (2) | +3.0 (6) |
| Original critical (22) | 4,800 | 0 (0) | +1.5 (3) | +2.0 (4) |

Cells show net game points and the number of improved continuations versus
the unmodified replay. Every improvement was a half-point; none of the
guarded continuations got a worse result or hit the ply cap. These are
endgame-conditioned results from small samples, with each FEN reused across
arms and node limits. They do not measure full-game Elo.

At 4,800 nodes the only original entry improvements in the four-piece arm
came from `KNvKP` (148,048 bytes on disk) and `KPvKP` (245,328 bytes).
On the held-out set the four-piece arm did not help at 4,800 nodes, and the
one success at 1,200 nodes came from `KRvKP` (179,408 bytes).
The narrower pawnless arm (`KRvKB` + `KRvKN`, 132,960 raw table bytes in total)
changed zero game results at 4,800 nodes across either entry cohort. Those
files are also much larger than the 7,680 bytes free on the installed 3.2
floppy. Decoder size and
68000 probe cost were not measured. The five-piece arm helped on both sets
and at both node limits; its held-out successes came from `KQPvKR`
(2,030,736 bytes) and `KRPvKR` (16,378,576 bytes) at 4,800 nodes.

Reproduce the pilot from this directory, setting `PY` to the interpreter that
has python-chess installed:

```bash
PY=/home/corban/chessmaster/.venv/bin/python3
$PY collect_selfplay_positions.py --games 100 --skip-openings 200 --seed 4 --nodes 1200 \
  --out results/selfplay_holdout_g100_n1200.json

for nodes in 1200 4800; do
  for cohort in entry critical; do
    $PY root_guard_match.py --input results/selfplay_g200_n1200.json \
      --cohort "$cohort" --nodes "$nodes" --out "results/root_guard_${cohort}_n${nodes}.json"
  done
  $PY root_guard_match.py --input results/selfplay_holdout_g100_n1200.json \
    --nodes "$nodes" --out "results/root_guard_holdout_entry_n${nodes}.json"
done

for batch in g200 holdout_g100; do
  out=root_guard_entry_n4800_pawnless
  if [ "$batch" = holdout_g100 ]; then out=root_guard_holdout_entry_n4800_pawnless; fi
  $PY root_guard_match.py --input "results/selfplay_${batch}_n1200.json" --nodes 4800 \
    --scopes 4 --four-piece KRvKB KRvKN --out "results/${out}.json"
done
```

## Full-game host self-play

The host-only `root5` build keeps the search unchanged and uses five-piece
WDL to prevent the selected move from throwing away a win or draw. `bound5`
also uses WDL during search: on non-check nodes immediately after a pawn
move or capture, a draw returns zero and a decisive result can cut off at a
winning/losing score bound. At the root it still lets Heracles choose among
WDL-preserving moves unless the selected move makes a worse outcome. The
normal engine build has neither change enabled.

| Build | Opening set | Nodes/move | Games | W–D–L | Elo (paired 95% CI) |
|---|---|---:|---:|---|---:|
| `root5` | Repository development openings | 1,200 | 600 | 243–123–234 | +5.2 [+0.9, +9.6] |
| `bound5` | Repository development openings | 1,200 | 600 | 248–124–228 | +11.6 [+3.5, +19.7] |
| Bounds and guard, up to 3 pieces | Repository development openings | 1,200 | 600 | 240–127–233 | +4.1 [−2.8, +11.0] |
| Bounds and guard, up to 4 pieces | Repository development openings | 1,200 | 600 | 234–130–236 | −1.2 [−8.2, +5.8] |
| `bound5`, eight-file subset | Repository development openings | 1,200 | 600 | 239–125–236 | +1.7 [−5.4, +8.8] |
| `bound5` | Lichess confirmation, first half | 1,200 | 2,378 | 961–513–904 | +8.3 [+4.4, +12.3] |
| `bound5`, fresh processes per game | Same confirmation openings, cache-control rerun | 1,200 | 2,378 | 959–516–903 | **+8.2 [+5.1, +11.3]** |
| `bound5` | Lichess confirmation, second half | 4,800 | 2,378 | 876–677–825 | **+7.5 [+0.1, +14.8]** |

The Lichess halves were fixed before the matches. Both colors played each
opening and games were scored without tablebase adjudication. Each `bound5`
confirmation match had one 400-ply cap, scored as a draw. Excluding the
capped pair gives +8.0 Elo [+4.9, +11.2] for the fresh-game rerun. The
4,800-node estimate remains +7.5 Elo [+0.1, +14.8]. Grouping by ECO code gives
[+4.8, +11.6] and [+0.07, +14.84], respectively. The fresh-game rerun
resets Heracles' evaluation cache between games and is a sensitivity check
on the same openings, not a second independent confirmation.
The subset contains the five three-piece files plus `KPPvK`, `KPPPvK` and
`KQvKP` (147,712 data bytes). Its footprint is a large fraction of the
158,208-byte app allocation on the bare System 6 floppy. The Fathom decoder
is a Linux host dependency.
Full five-piece probing improves fixed-node play, but its data and decoder
are not a Macintosh Plus solution.

An additional match put the same engine with the existing partial six-piece
tables against the complete five-piece build. At 1,200 nodes, 350 pairs
from the second Lichess cohort scored 279–134–287 for the partial-six arm,
**−4.0 Elo [−8.1, +0.1]**. This only tests the installed coverage. No further
six-piece files were downloaded.

### Reproduction

Fathom revision `c9c6fef0dddc05d2e242c183acf5833149ab676d` was used for the
host probes. The opening generator uses the Chessmaster project's
`eval/data/lichess_openings.tsv` (SHA-256
`562f9370bf0bbd0aa3e39b80d617341ba95b9e5196a6b41a49db41b9eb867cd8`),
deduplicates named opening positions, excludes the repository's development
positions, and splits a seeded shuffle into two disjoint 1,189-pair cohorts.
Run from the repository root:

```bash
PY=/home/corban/chessmaster/.venv/bin/python3
TRIAL=heracles/tuner/tb_trials
OUT=/tmp/opencode/heracles-syzygy
bash "$TRIAL/build_host_wdl.sh" /path/to/Fathom "$OUT"
$PY "$TRIAL/confirmation_openings.py" \
  --lichess /home/corban/chessmaster/eval/data/lichess_openings.tsv --out "$OUT/decks"
for nodes in 1200 4800; do
  HERACLES_TB_PATH=/home/corban/syzygy/3-4-5-wdl \
    $PY heracles/match/node_match.py "$OUT/bound5/heracles" "$OUT/base/heracles" \
    --openings "$OUT/decks/confirm${nodes}.fen" --nodes "$nodes" --workers 5 \
    --results "$OUT/bound5_confirm${nodes}.json"
done

HERACLES_TB_PATH=/home/corban/syzygy/3-4-5-wdl \
  $PY heracles/match/node_match.py "$OUT/bound5/heracles" "$OUT/base/heracles" \
  --openings "$OUT/decks/confirm1200.fen" --nodes 1200 --workers 5 --fresh-games \
  --results "$OUT/bound5_fresh1200.json"
```

### Macintosh Plus candidates

- **KPK DTZ:** `export_kpk_dtz.py` converts `KPvK.rtbz` from the Lichess
  Syzygy mirror to a 32,362-byte LZSS table (196,608 bytes unpacked). Its WDL
  agreed with Heracles' existing KPK bitbase at every index. The engine keeps
  a drawing defense and uses distance-to-zero to convert wins sooner.
  A seeded 1,200-position probe matched Syzygy WDL throughout; winning moves
  were within one ply of Syzygy's distance. The candidate split the 2,378
  confirmation games exactly (940–498–940; every opening pair summed to 1).
  The 174,720-byte MacBinary booted and passed all three 68000 perft checks
  on a test disk without Finder; it exceeds the standard disk's app budget.
- **Exact three-piece WDL:** reuses the existing KPK bitbase and recognizes
  bare-king endings with one minor, rook or queen. It uses the same root
  guard and search bounds as the five-piece host trial and adds no table
  data. Exhaustive comparison of 1,945,584 legal three-piece states with
  White owning the extra piece matched Syzygy at every state. The Mac app
  grew by 1,601 bytes and fit on the stock 800 KB image with 5,632 bytes
  free. Max Plus passed all three 68000 perft checks; the
  six-position benchmark was 598 → 587 NPS. At 1,200 nodes the host match
  scored 939–504–935, **+0.6 Elo [−0.6, +1.8]** over 2,378 fresh-process
  games. At 60+1 in Max Plus, the candidate scored 447–261–492 in 1,200 games
  played to completion: **−13.0 Elo [−27.4, +1.3]** (paired 95% CI),
  at 649 → 642 NPS. There were 939 checkmates, 261 rule draws, and no
  adjudications, time losses, or capped games. Neither compact candidate
  demonstrated a strength gain.

The Retro68 CMake options are `-DHERACLES_KPK_DTZ_INCLUDE=/path/to/header-dir`
and `-DHERACLES_SMALL_WDL=ON`. Use one option per build to reproduce the
separate experiments. The normal Mac build defaults to neither.

```bash
mkdir -p "$OUT/dtz"
curl -fsSL https://tablebase.lichess.ovh/tables/standard/3-4-5-dtz/KPvK.rtbz \
  -o "$OUT/dtz/KPvK.rtbz"
$PY "$TRIAL/export_kpk_dtz.py" --wdl /home/corban/syzygy/3-4-5-wdl \
  --dtz "$OUT/dtz" --out "$OUT/kpk_dtz_data.h"

$PY heracles/match/sprt.py --base "$OUT/base_confirm_800k.dsk" \
  --test "$OUT/small_confirm_800k.dsk" --openings "$OUT/decks/confirm4800.fen" \
  --tc 60+1 --max-games 1200 --workers 7 --no-sprt --no-adjudication
```
