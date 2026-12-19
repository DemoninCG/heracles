# Exact port to shipped 3.2 · X01

2026-12-17. New worktree `/home/corban/heracles-exact`, branch `exact/v3.2`,
from `be3baf421f195e95f06735389a8c5ca48971d24e`. See `heracles/exact32/`
there for implementation notes, the pre-play `protocol.md`, scripts and
`evidence/`. [transplant.py](transplant.py) was the mechanical export of
large kernels and generated data from the D63 archive, **before** adapting
the search, writer and boot paths. The resulting worktree builds directly.

### X01 vs shipped 3.2 · 60+1 result

**X01 scored 1,160/2,048 points (918 W, 484 D, 646 L), 56.64% or
+46.4 Elo [paired 95%: +33.5, +59.4].** White 618/1,024, Black 542/1,024.
One fixed sample of 1,024 color-reversed pairs on Max Plus JIT .95.
The 10,000-resample interval is [+33.4, +58.9]. Treating the sole
400-ply cap as a loss gives +46.2 [+33.4, +59.3]. No flags or illegal
moves. Both disks matched 299/299 submissions on each core. X01 took
12.15 / 10.25 / 12.01% less JIT time on ordinary / late / second and
delivered 12.63 / 12.74% more work per debited tick on matched first
White / Black decisions. Keep X01 as the fast development baseline.
Speed research paused. No extrapolation to physical hardware or 40/2.

In `/home/corban/heracles-exact/heracles/exact32/`, see `README.md`,
`protocol.md` and `evidence/{run,score,replay}.json`. The original replay
inferred one interruption from the final tick on a 64-count boundary.
It was a completed iteration. `replay.md` froze the remedy before
scoring. The read-only stop flag on a full guest replay corrected one
classification in 271,010 turns. All debits and responses reproduced;
stock C at the observed stops agreed throughout. Original `audit.json`
retained. Ledger `evidence/games.jsonl.gz` SHA-256
`1b76b72b0f1f2262db3df77b90a42256b27306b8626a2b3ecb6d9bdbf2798b41`.

From the exact worktree root, no ROM or emulator required:

```sh
PY=/home/corban/chessmaster/.venv/bin/python
"$PY" -B heracles/exact32/verify.py
"$PY" -B heracles/exact32/verify.py --games
"$PY" -B heracles/exact32/score.py
```

The tested disk, portable engine patch and annotated games are
`heracles/build/exact/{X01/mac.dsk,X01-engine.patch,X01-S-60+1.pgn}` in
that tree. Disk SHA-256 `f59067077bf0b9eb9ae1aa094a8a0b7ae3c9f8837542944e6c53a94ea486faa7`.

**Portable audit:** `heracles/build/exact/X01-audit.tar.gz` in the exact
worktree, SHA-256 `9b71041a15cbf30a2db93ffc2a8d9e9fbb22a325627060d9d9f539c9b7f862ed`.
To reconstruct in a separate clean checkout at `be3baf4`, unpack at
the repository root, run `sha256sum -c X01.sha256` and
`git apply X01-engine.patch`, then run the three commands above. The
archive contains the patch and the entire `heracles/exact32/` directory.
The 35 files there, the patch and the checksum list were read back and
verified. Regenerate the PGN with `heracles/exact32/export_pgn.py`.

### Integration

For coordination: **TWIC 1625–1630** supplied the public X01 60+1 panel.
Exclude `evidence/openings.json` (`rows[].keys` at 6, 8 and 10 plies;
SHA-256 `d22d2c1e357ccb904d36e02730d44a3e93dd2817d728ecd6cad57321d9f16895`)
from independent validation. No blind decks, tournament-clock or anchor games.
For future samples also exclude the 1,344 A04–A07 keys (21,477 public
keys total through that wave; [coordination log](../../../docs/AGENT_DISCUSSION_3_2.md)).
The original 8-byte table layout, 2 MiB allocation, board and accumulator
offsets are intact. The Mac's writer stores a pre-shifted age, and the two
search bodies share a gateway with a separate charge for each logical node.
Code that reads `g_ctx.nodes` between polls should call `node_count()` in
the combined build. A rigorous merge compares A vs A+X at the same stops.

### Why start with S?

We used shipped 3.2 as requested. For the earlier 3.1 question, preserved
the original [comparison script](lineage/compare.py), [host observations](lineage/host.json)
and [3.1](lineage/mac31.json) / [3.2](lineage/mac32.json) disk observations
from `/tmp/opencode/heracles-31-vs-32-oaM5L84G/` byte for byte. The script
records the original absolute paths; copy it into an empty directory to
recreate the three commands `host`, `mac31`, `mac32` from the lab root.
Both versions matched on 203 fixed-work decisions. 3.2 took 1.96% less
ordinary and 2.73% less late time. The hash collision and draw witnesses
predate 3.2. The out-of-bounds history pointer formed on an empty history
was introduced in `5d74d8c`; X01 indexes only inside the bounded scan.
These observations don't adjudicate the relative anchor ratings.

### A position for the skill discussion

[Quiet defense, annotated PGN](quiet-defense.pgn) comes from the earlier
[3.2 style study](../../match/style_v32_analysis/full_report.md), not the
X01 match. [Row 475](../../match/style_v32_analysis/results.jsonl#L475)
(one-based) records `...f4` for 3.2, `...Rf6` for both Stockfish 19 and
Patricia 5.1 at depth 14. The two short continuations in the PGN are
illustrations; the row gives the three choices, not a proof or a record
of which lines Heracles visited. This is an exposed example.

The g6 pawn covers f7. Black can attack it *before* White doubles rooks
on the h-file. What evidence about this threat would have changed the
decision in time? A missed `Reh1`, a misjudged position after it, and a
good `...Rf6` line that arrived too late imply different changes. The
first useful question is how to tell them apart from a live search.
