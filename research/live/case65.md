# A draw one tempo away

Why can more work before the opponent's move make the next decision worse? This example is deliberately selected: it was the largest negative Stockfish swing when increasing preparation at fixed answer budget on the 420 agreed first moves. [Plan](case65-plan.md) · [Detailed records](case65.jsonl.gz)

```text
8/8/8/7b/3k4/1Bp5/4K3/8 w - - 4 53
```

Development turn 65 (TWIC 1586, game 1934). Heracles played **53.Ke1** after either 16,384 or 32,768 counts. Both Ke1 and Kf2 draw; Kf1 loses. After Reckless's **53…Kd3** the position was:

```text
8/8/8/7b/8/1Bpk4/8/4K3 w - - 6 54
```

**54.Bd1!** is the only drawing move of eleven. For example, 54…Bxd1 55.Kxd1 leaves a drawn pawn ending. Against **54.Ba4?**, there is exactly one winning reply among twelve: **54…Kc4!**. All nine White moves then lose. The natural immediate 54…c2 only draws. Intriguingly, after 54.Bd1 Bf7, **55.Ba4!** becomes the *only* draw. The same destination was right a move later. The independent [Lichess lookup](https://tablebase.lichess.ovh/standard?fen=8/8/8/7b/8/1Bpk4/8/4K3_w_-_-_6_54) gives DTZ 19 and DTM 41 from Black's turn after the immediate Ba4. I checked the alternatives with the [Syzygy files](https://tablebase.lichess.ovh/tables/standard/3-4-5-wdl/) and python-chess on the host. The playing program never sees the tables.

## The same position and the same clock

Allow exactly 16,384 for the answer. Use the same preceding public moves and repetition history throughout. S and L here denote the short and long preparations. In this table the raw evaluation cache follows the TT; changing its source did not change any choice in the full crossover.

| TT | Histories | Submitted | Internal score | Depth |
|---|---|---|---:|---:|
| S | S | Bd1 | −135 | 11 |
| L | S | Bd1 | −90 | 11 |
| S | L | Bd1 | −177 | 12 |
| L | L | **Ba4** | −106 | 12 |
| cleared | cleared | Bd1 | −119 | 9 |

I crossed eight sources of private information independently: TT with age, raw evaluation cache, quiet history, countermoves, capture history, continuation history, pawn correction and sequence correction. Of the 256 restored combinations **44 lost the draw**. All used the longer TT. Starting at all-short, the inclusion-minimal sets of changes sufficient to lose were:

- TT and countermoves;
- TT, quiet history and continuation history;
- TT, quiet history and pawn correction;
- TT, continuation history and sequence correction.

This relationship is not monotone. At all-long, replacing **any one** of TT, quiet history, continuation history or pawn correction by its earlier contents restored the draw. A longer TT alone never spoiled the all-short choice. The mixed states are controlled interventions and may be unreachable in ordinary play.

## How did it happen?

1. Both preparations left the **same** depth-five entry under Ba4, with …Ke3 as the hash move and a bound of −212 from White's perspective. Ke3 in fact draws. The bound kept Ba4 out for several iterations. With short histories the first depth-six probe of Ba4 came in iteration 10, at count 4,156 with the shorter TT or 7,108 with the longer TT. With long histories it came in iteration 8, at 934 or 1,603. Different search reductions changed how soon the old bound stopped settling the question.
2. With both sources long, the ninth iteration failed high twice, widening the upper edge of the window, then failed low at [−130, −81]. The Bd1 child returned −135. Ba4 returned −130 from a narrow scout. Neither was an exact comparison. The next attempt started with Ba4, using a wider [−185, −81] window.
3. **At count 3,274, Black's reply search spent 817 entries under Ba4.** It gave 756 to …Bg4 (a draw). The only win, …Kc4, was tried late, at count 4,081 with nominal remaining depth three, window [−137, −136] in White's perspective. It returned −111 after only **three entries**. The engine had a reason to stop: this appeared to be worse for Black than the earlier reply. Its conclusion about that inequality was wrong. Ba4 scored −136; a scout of Bd1 returned −136 too and never received a full re-search. The iteration finished at 4,287.
4. In the last completed attempt at depth 12, the branch starting at 11,428 spent 1,967 entries on Ba4. It gave …Ke3 1,531 and **…Kc4 two**. Bd1 met a one-entry cutoff. At 13,411 the iteration completed at −106. The losing choice persisted through completed depths 13, 14 and 15; depth 16, finished at 85,972, returned to Bd1. The mistake was already present in completed work.

At every tested multiple of 256 from 2,048 through 32,768, plus eight higher budgets through 524,288, the shorter preparation found the draw: 129/129. Longer preparation missed at all sampled budgets from 4,352 through 65,536 (114 misses). Cold play missed from 3,072 to 15,360 (49 misses). These samples along a deterministic search are highly correlated. They map the persistence of one failure. They give no reason to prefer smaller tables or to reset a player's memory generally.

### Reproduction

`python -B research/live/case65.py` recounts the archive. For a new run, put the [SHA-256 manifest](https://tablebase.lichess.ovh/tables/standard/sha256) and the WDL files `KBPvKB`, `KBPvK`, `KBvKB`, `KBvKP`, `KBvK`, `KPvK` in `research/live/build/syzygy/`. Use `--run` with a fresh archive destination. [case65.py](case65.py) checks each supplied file and the eight original state combinations. In [detail.inc](detail.inc), `calls` lists the first three plies of main and quiescence calls, including passes and exclusion probes. [The field list](case65.py) gives their order. Alpha, beta and scores are in White's perspective; TT flag is local (1 exact, 2 lower, 3 upper). Interrupted calls have null values. An early bound and a later right choice do not prove that the player anticipated the right moves.
