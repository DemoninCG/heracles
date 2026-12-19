# D15 · Does a raw move make a good address?

Before any implementation or timing, after seeing Sol's [QS
anchor](distinct/anchors/QS.json). D14's other responses are not inputs
to this lock. Follow a surprising design irrespective of D14 retention.
One isolated SprintAD reference, four fixed alternatives, no schedule
search, no player changes. Keep all results.

* **W** translate QS as written: `NewPtr(0xff00)`, `m ^ 0x4000` as
  boot word index, doubled signed raw move as hot index at midpoint,
  keep the full move for nonzero handlers, fall back to old code if null.
  Use a Mac allocation wrapper if needed. Count resident and boot costs.
* **C** test the D14 operator's counted-loop rival. One unknown disappears
  each step, even when the front stays put. Use a DBRA decrement on
  nonzero handlers and the DBNE idiom to combine the zero branch with
  the count. Read the two bytes with postincrements; restore the pointer
  on negatives. Keep existing offset tables and bit masks.
* **H** the matched small hybrid: C, and mirror the flag aliases into
  the unused bit-3 holes of the existing two byte-indexed tables at boot.
  Remove both masks. The anchor suggested alias copies; they can be done
  in the existing storage since quiet subtypes use only bits 3 and 11.
* **J** full hybrid: W with C's loop and postincrement. Prediction J beats
  W and H. Charge the large table **against H**, including memory and
  startup, not just against the baseline. Prefer H unless J saves another
  0.25% of stock ordinary time over H with no aggregate late regression.

All ports require full host identity, 1.5 MiB TT, 8 free blocks, linked
diagnostic equivalence, fresh independent C-vs-guest partition comparisons
including all 16,384 flagged index combinations, sentinels, ties, signed
extremes and 0/218 boundaries. Check allocation failure on both large
ports. Require all handoff gates and 203 fixed submissions. Compare the
preferred hybrid against its simpler rivals and stock (0.25% ordinary
floor, no late loss); check it with the interpreter. Keep the short
9-search bench distinct. This tests assisted composition, not blind
author or router selection. No clock gain, transfer or game claim.
