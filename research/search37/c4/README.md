# C4: the frozen successor of Heracles 3.6

1 January 2027. This is what the optimization pass has to reproduce. Every decision, match and rejected idea is in [../PLAN.md](../PLAN.md); the discussion is in [round table 2](../../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md).

**Status:** decisions frozen, checked on the host at equal counts. **No Mac build exists and no running cost has been measured.**

## Files

| File | Use |
|---|---|
| `engine.c` | the player as tested; it includes the shipped sources in `heracles/engine/` and `research/simple/` |
| `settings.json` | the 32 settings that differ from `engine.c`'s defaults; with `rc=0` the same program plays released 3.6 |
| `X2_WISE_P17_G2.nnue_data_v33.h`, `.nnue_lanes.h` | the network, same shape as 3.6's, and its Mac lane order. Keep the pair together |
| `zrt_eval_v2.h` | the table for attacked pieces |
| `SHA256.txt` | hashes of all of these and of the program that played |

Build with `python -B research/search37/make.py --c4`. That gives `build/c4.exe` with the right network but default settings: send it `set NAME VALUE` for every entry of `settings.json` before the first search, or it plays another player. `match.py`'s `Engine.settle` does this.

## What is new against 3.6

**Evaluation**

1. A new network, the same 112-wide shape. Nothing changes on the Mac but the numbers.
2. `zrt`: 224 bytes that score pieces attacked by pawns and knights. Added when the network is computed, before the evaluation cache.
3. `gm`: in heads 3 to 5 the part on top of material is multiplied by 264/256.
4. Correction of the score by six tables instead of two: pawns, minor pieces with kings, White's pieces, Black's pieces, the last two moves, and the last move alone. They are also used in quiescence (`qcorr`) and on cache hits at the frontier (`frc`). Fail-lows won by any tactical move teach them too (`lfl`).

**Move order and search**

5. Continuation histories of one and two plies in a new hash, and a history by pawn structure in 64 classes (`ph`).
6. Reverse futility whose margin grows more slowly with depth (`rfpc`).
7. `sneg`: where a cutoff is expected and the singular test fails, the table move is searched one ply less.
8. `iirc`: where a cutoff is expected and the table entry is four or more plies too shallow, one ply less.
9. `hnd`: the depth follows how a reduced move turned out.
10. New values for about 20 constants.

## Evidence

All at equal counts, so **no figure here includes running cost**.

| Test | Result |
|---|---:|
| C2, the version before last, over 3.6, self-play, 163,840 counts, 1,024 pairs | +84.4 [+74, +95] |
| C3 over C2, self-play, 65,536 counts, 2,048 pairs | +25.5 [+18, +33] |
| **C4 over C3**, self-play, 2,048 pairs on fresh openings | **+12.4 [+5, +20]** |
| **C4 over C3**, six outside engines, 256 openings each | **+1.6 [-12, +15]** |
| C3 over 3.6, the same six engines, 512 openings each | +78 [+68, +88] |

| Quality of moves, C4 less 3.6, points per 1,000 moves, Stockfish 19 / 10 | +1.50 ± 0.43 / +1.93 ± 0.45 |
| Quality of moves, **C4 less C3** | **-0.05 ± 0.40 / +0.12 ± 0.41** |

Outside engines count, not self-play. **C4 is about +80 over 3.6 there.** Its step over C3 shows only in self-play: neither the outside engines nor the quality of moves can tell the two apart. My estimate from all three is +5 or so, ± 4. The five changes of that step (`sneg`, `iirc`, `hnd`, `gm`, `rfp` 83 instead of 87) are independent of each other. **If one of them is slow or awkward on the Mac, leave it out;** with all five gone the player is C3.

## Memory on the Mac

| | 3.6 | C4 |
|---|---:|---:|
| Continuation histories | 128 KiB | 128 KiB |
| Correction tables | 96 KiB | 324 KiB |
| Pawn-structure history | - | 128 KiB |
| Evaluation cache | 512 KiB | 256 KiB |
| **Together** | **736 KiB** | **836 KiB** |

The host has always played C4 with the 256 KiB cache and the 1 MiB transposition table. The extra 100 KiB has to come from the speed tables that fill the rest of the heap, or from the [minimal floppy](../../../floppy/README.md), which leaves about 137 KiB more memory free than the System 6 one.

## Before changing anything for speed

- **Arithmetic.** Several intermediates leave 16 bits in real games: the weighted correction sum, its gain product, the learning products, history times nine in reductions, and the null-move gap times six. Follow [Astra's port checklist](../../c3check/REVIEW.md#port-checklist) line by line. Truncating division and arithmetic shifts are not interchangeable.
- **The 264/256 scale cannot be folded into the network's lookup words.** One entry would overflow. Apply it after the sum and the shift, in 32 bits, then add `zrt`, then cache.
- **Dead code in the host:** the four-ply slots (`slot4=0`, `wc4=0`) and every rule at 0. The host still writes one unused correction cell; a port need not.
- **Test for identity first, speed second.** The host answers `["move", score, depth, counts, misses]` for any position and history; a Mac build must return the same first four fields.
- **Price of time.** Our estimate is 185 self-play Elo per doubling: 5% more time per count costs about 13, 10% about 25.

## Pondering

3.6's pondering is worth **+61 [+52, +70]** self-play Elo to C3 with the guesses and thinking times of players rated 2600 or more (P1). **Banked time adds another +15.5 [+9, +22]** over that (P2, 2,048 pairs, z 4.6) at the same total clock, so it belongs in the port:

1. After a right guess, go on from the ponder search: no new table age, no ageing of the histories, first iteration at the depth it had reached.
2. Count the time already pondered on this move as time spent on it. Aim every move at the same total, pondered and own together, that the remaining clock can keep up until the time control. The match used at least 0.08 and at most 3 average moves of own time. `level()` and `Player.move` in [pondermatch.py](../pondermatch.py) are the exact rule.
3. After a wrong guess, play as 3.6 does. A second guess is not worth it (`pondering.py`).

Pondering stays off by default in every test that compares versions.

## Not used

`research/search37/final.jsonl.gz`, 2,048 openings from 1,229 families that appear in no other set, is untouched. It is meant for the release match of the finished Mac version against 3.6.
