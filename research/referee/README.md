# Which direction next? A review of FRONTIERS.md, and one new idea

29 December 2026 · Independent review of [bigdata/FRONTIERS.md](../bigdata/FRONTIERS.md) · [Plan, with every later addition dated](plan.md)

**Smallest reproducer.** Take a position from 3.6's search and look at all its quiet moves. 3.6's errors on the resulting positions correlate at **0.78**. Of 130 cp of error against Stockfish, 115 is shared by the whole family of moves ([family.py](family.py)). 3.6 evaluates each child separately and mostly repeats the same mistake.

## Summary

1. **`RAM1C` is real and holds at tournament length**: +56 [+42, +72] at 65k on 512 new starts, +51 [+33, +69] at 164k. At 10% extra time and with memory that exists, it scored +9 [−6, +24]. The port decides.
2. **Policy V1 does not pay for itself, and +80 to +130 is not supported.** The oracle behind it is real, but costs 2.5 times as many teacher evaluations as replacing every static evaluation.
3. **Speed is worth more than the project assumed.** 25% more counts gave 3.6 +80 [+58, +103] at 65k.
4. **Pricing families of moves works at equal counts**, without evaluating any quiet child: +33 [+14, +52] at 164k with 27% fewer network evaluations. Its cost on a 68000 is unmeasured.
5. **Longer games did not rescue anything.** Gains and the price of time both stayed about the same from 65k to 164k.

## How it was measured

Host games against 3.6's decision rules at fixed counts, both colors, on 512 starts from TWIC 1570-1577 that no study had used ([starts.py](starts.py)). `second` and `confirm` remain unspent. The player is patched from bigdata's sources and replayed 48 of its published games move for move (`match.py --verify`). Brackets are 95% intervals clustered by opening family. 163,840 counts is about three minutes on the Mac Plus. No move or time was measured on a 68000 here.

## The recommendations in FRONTIERS.md

| Recommendation | Verdict | Why |
|---|---|---|
| 1. Ship `RAM1C` | **Agree on the order, not on "guaranteed"** | See below |
| 2. Policy V2, +80 to +130 with `RAM1C` | **Research, lower target** | V1 adds nothing to `RAM1C` at its measured price: −1.6 points [−7.3, +4.1] in bigdata's own games |
| 3. `F7` as an optional speed layer | **Move up** | 9-13% of time would be worth about +35 to +50 at 65k if quality holds |
| 4. Graph network in reserve | **Agree** | At its corrected 1.53x cost it is about even or worse, not +5 to +15 |

**Corrections to the text.**

- **Oracle calls.** "3.8% of nodes" counts nodes sorted. Each asks for about 21 Stockfish evaluations, 13,000 per move against 5,100 for every static evaluation.
- **Super-additivity** is +2.9 points [−3.5, +9.3]. Not established.
- **Memory.** "2.5+ MiB freed" is the memory that the transposition table, evaluation cache and edge bank already use. The minimal disk leaves 319 KB of heap ([boot](../boot/README.md)); `RAM1C` needs about 885 KB more than the tables it replaces. Halving the table and the cache cost nothing measurable at 65k (+10 [−11, +31]).
- **Price of `RAM1C`.** The 1.04x kernel leaves out key upkeep, index formation, weights and learning. Counting operations gives 8-10% for a plain port ([ramcost.py](ramcost.py)). [C4](../../docs/TRIED_IDEAS.md), a real port of two extra tables, measured 6.93% and is not cited.
- **Training targets** were Leela self-play moves (test80), not Stockfish search.
- **`P2`**, a wider policy that scored slightly lower offline than the narrow `P1` with the same settings, is not mentioned.

### What the policy oracle is made of (16k, 256 starts)

| Quiet moves sorted by | Elo |
|---|---:|
| Its exchange guard and check bonus alone | +17 [−6, +40] |
| The same with 3.6's own evaluation of each child | +13 [−11, +37] |
| The same with Stockfish's evaluation (the oracle) | +112 [+90, +134] |
| Stockfish's values also decide each move's futility | **+187 [+161, +216]** |

Looking a ply ahead is worth nothing by itself. The knowledge is. Values are worth more than ranks.

### Better targets and more capacity (16k, 256 starts)

| Policy | Gap to the oracle closed | Elo at equal counts |
|---|---:|---:|
| V1 | 30% | +40 [+16, +64] |
| Same size, taught the oracle's values at real search nodes | 35% | +35 [+13, +57] |
| Four times wider | 39% | +65 [+42, +89] |
| 1.6 million weights, for reference | 39% | |

Offline agreement was a poor guide again: the wide network beat its small sibling by +30 [+1, +59] after closing 4 points more of the gap.

## `RAM1C`

| 65,536 counts for 3.6 | Elo |
|---|---:|
| Equal counts, 512 starts | +56 [+42, +72] |
| 1.10x time, full memory, 256 starts | +3 [−18, +24] |
| 1.10x time, smaller table and cache, 512 starts | +9 [−6, +24] |
| Equal counts at 163,840 | +51 [+33, +69] |

## What is time worth?

3.6 against itself, 256 starts each ([exchange.py](exchange.py)):

| Change in counts | Elo | Per doubling |
|---|---:|---:|
| Half, at 65k | −173 [−197, −151] | 173 |
| Half, at 164k | −162 [−187, −139] | 162 |
| 9% fewer, at 65k | −44 [−64, −24] | 318 [170, 466] |
| 25% more, at 65k | +80 [+58, +103] | 249 [179, 321] |

**Small changes moved results more than the slope over a full doubling predicts.** `RAM1C` lost about 50 for the same 9% as well. I have no explanation. Do not price a 5-10% cost with 141 per doubling; play the priced match.

## Price families, not positions

**Observation.** Among siblings, 3.6's own evaluations leave 61 cp of the 64 cp by which they differ. A 35,000-weight move table leaves 53. Both together leave 52. Given the table, evaluating the child adds almost nothing.

**Design** ([familyplay.py](familyplay.py)). When a node is about to try quiet moves, one judgment sets the level of the family and the table sets the differences. The price orders the moves, decides each move's futility, and becomes the child's static score. Captures, promotions, checks and losing moves keep 3.6's evaluation.

| Where the level comes from | Its error | 16k | 65k | 164k |
|---|---:|---:|---:|---:|
| 3.6's score of the parent | 123 cp | +27 [+3, +50] | +20 [−1, +42] | |
| Small network on 3.6's existing inputs | 95 cp | +52 [+28, +76] | +28 [+7, +49] | **+33 [+14, +52]** |
| The same with retaught inputs | 92 cp | +48 [+25, +71] | +35 [+14, +56] | |
| Stockfish plus 60 cp of noise (128 starts) | about 60 cp | +178 [+142, +219] | | |
| Stockfish (128 starts) | about 20 cp | +262 [+219, +312] | | |

It prices a family at 7-8% of counts and saves 24-27% of 3.6's network evaluations.

**What it may cost (estimate).** The saved evaluations are worth roughly 900 clocks per count, or 12,000 per family. At +33 it could also afford some slowdown, which puts break-even near 21,000 to 28,000 clocks per family for the table and judge together. bigdata put a similar table at 32,000 as written and 14,000 to 16,000 optimized.

**What would sink it.** A cost above that; the exchange test per quiet move, which this prototype runs for free and a port must replace; or a judge that cannot get much below 95 cp. Noise added to Stockfish is also kinder than a network's systematic errors.

## Ruled out by the census

At 65,536 counts ([census.py](census.py)): capture searches average 1.53 nodes and 78% stop at the first, so replacing them could save at most about 11% of counts. 35% of visited positions repeat within a search, which caps a tree held entirely in RAM at about 1.5x speed.

The linked 3.6 program holds 45 instructions with a better encoding among 27,853 in its hand-written hot files ([encodings.py](encodings.py)). Rewriting them as raw machine code would gain nothing.

## What I would do next

1. **Family pricing, judged at equal counts.** Combine it with `RAM1C`, which it has not met. Use the wider table. Replace the exchange test with cheap flags. Then improve the judge: from 95 to 60 cp is the largest gain in sight.
2. **`RAM1C` as the base layer** of the next version, with a smaller table and cache.
3. **`F7` under both**, since each remaining evaluation gets cheaper. Its accumulator can feed the judge.
4. **Then the dedicated optimization run**, with a priced match on `second` before anything is called a gain. Keep `confirm` for the finished player.

Policy V2 is absorbed by the first item: the move table is a policy that returns centipawns.

## Reproduce

`make.py`, `match.py --verify`, `match.py --report`, `match.py --versus A B`, `exchange.py` recount everything from [matches/](matches/). `pilot.py roots`, `pilot.py nodes`, `inherit.py nodes`, `inherit.py train`, `level.py --small` and `familyplay.py --build -43 1.0` rebuild the networks and the player (about 1.5 GB in `build/`, not tracked). The networks were taught on TWIC 1538-1567.
