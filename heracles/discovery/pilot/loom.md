# D36 · Fit an extra cache without a new move-time instruction

After [D35b](bridge/result.json), before any packing runs or new model
requests. The pass bridge is parked. W clears the late-led funding gate.
Current J has only **16,026** observed heap bytes over the floor, and
W's 4096 bins for every entry would cost 64 MiB. Price a potential
16,384 × 8-byte auxiliary store first. Can we pay all 128 KiB out of
the **second level of the NNUE difference directory**? The next study
still has to show that any such proof actually pays. No change to the
search, TT or machine in this solve.

## Operator's invariant

* [D28](edges.md) allowed arbitrary impossible producer pairs to read as
  misses. In fact the second level only receives genuine made moves
  along the two-view fast path. Keep **every** empty-board geometry
  of both colors (including all king steps), push/double/diagonal/EP and
  all quiet and capture promotions. Castles are excluded at the producer
  and both consumers by the rook field. Promote from a row with no
  ordinary outgoing pawn edges: give such starts one shared 128-long
  zero row. Other impossible targets can alias other starts' words.
  A legality or move-encoding change would need this invariant rechecked.
* Leave all offsets, scaled `pc:from`, raw `to`, absolute pointers,
  arithmetic negatives, zero checks, captures, mirrors, 3,904 vectors
  and slow paths alone. Translate the nonempty origin rows of **one
  color** by independent nonnegative word offsets (word here = 4 bytes).
  For each origin place its live target set at the first offset where it
  misses all previously placed cells. Keep `width=max(offset)+120` so
  even the empty parts of the last row are in bounds. For the other color
  use `2*width−120−offset` of the origin rotated by 180° (type unchanged).
  This both reverses pawn direction and reflects every occupied index
  about `2*width−1`. Store at most 384 shorts on disk. Start pointers
  are established at boot; no run-time transforms. Keep a distinct zero
  region. Net contiguous bytes reclaimed = `196608 − 8*width`.
* Solve from empty-board attacks, verify independently with piece
  geometry formulas. Reconstruct every claimed lookup using both
  mirrors, capture the zero misses, signs and reverse uses. Check against
  all three archived D28 traffic arrays. Archive the actual offset table,
  counts and collision witnesses for (i) failing to mirror the origin,
  (ii) routing promotions into an occupied plane. Require exact identity
  on the promised domain. No change to the implementation until a new
  lock. Only a valid layout freeing ≥131,072 bytes can proceed.

## A small executable design space

D28's priced incumbent did not diversify the authors. Test **marginal
cost by group** (D24) instead on an executable ordering task. This is
not free invention: the operator supplied the packing law and grammar.

* A program supplies a permutation of `PNBRQK` and an ordered list of
  1–5 distinct signed sort keys, including `+T` once (piece order; may
  be any priority). Final tie by White origin number. `N` targets, `S`
  inclusive 0x88 span, `L/H` lowest/highest target, `R/F` rank/file,
  `Y/X` rank/file distance to nearest edge, `C` other rows with a common
  target, `D` number of distinct same-row positive target differences.
  `+` ascending, `−` descending. Input order matters: no hindsight choice
  of placement or relocation. Use all nonempty White rows together.
* Two operator programs: G = `QRBNKP -N +T` (large rows first);
  G2 = `QRBNKP +T -D -N` (keep related shapes together). Also report
  original file order `PNBRQK +T` and a random permutation of the **rows**
  with Python RNG 321236. For the enhanced packet remove one type at a
  time from G and report **actual** change in width and live cell count,
  including negative changes. Both packets include G, its full price
  and type counts. No mutation prices in either.
* Sol and Astra medium, F and F+ each once, D28 schedule, no retries.
  One program each, strict JSON. Invalid, error or missing pays zero
  bytes saved including in the hybrid step. Log every request. Keep
  the marginal table here only if both authors do at least as well on
  bytes and the mean gain ≥2,048 bytes, direct programs alone. Report
  duplicates, comparisons with the deterministic programs and follow-ups.
* Give each of G, G2 and four author configurations **every** single
  transposition of two types in its permutation (15 plus original, same
  key priorities). This is the hybrid step. Choose by smallest width,
  then original before swap, then lexicographic pair of indices. Best
  of all six expanded programs is the engineering nominee, ties in
  `G G2 SF LF Splus Lplus` order. File and random are diagnostics only.
  Keep the neighborhood if it improves the best original by ≥2,048 bytes.

## Recognition blind to the other twelve moves

How to choose the program to give one local solve if only one fits the
budget? H ranks direct reclaimed bytes. H+ also sees three swaps (0,1),
(2,3),(4,5), ranks by **best** revealed price including the original.
Ties in the fixed configuration order. Target regret = bytes short of
best expanded program. Keep H+ only for ≥1,024 bytes lower regret.

If both choose the same configuration, or fewer than two distinct
valid author programs, skip router calls. Otherwise use the same six
anonymous options, D27 orders, Jev / Gemini Decision 2 / Astra, base
and enhanced menus as above. Give no family labels, no transfer labels,
same goal in both orders. Seal choices before any other swaps. One
request each per order and menu, no retries, error scores zero bytes
reclaimed. Retain the added probes for models only on lower mean regret
with no model worse. Report uniform. These are development diagnostics
on one instance. Neither model preference nor chess strength follows.
