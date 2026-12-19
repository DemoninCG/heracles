# D37 · Can J actually lend the search 128 KiB?

After [D36](loom/result.json) `dd9373fce4a698963201eb56a438b448e9f05a4f41bbec24002f87aacf4fdfed`.
Before any packed build. One disk SPool (`d37-P`), J parent. Implement
the winning direct SF layout at boot. No new move-time instruction. Ask
the memory manager for **one** non-moving allocation after the full TT,
packing the mover bank first and **actually reserving** a contiguous
131,072-byte tail. Clear it; reference no contents in the engine. Keep
the usual heap guard and direct fallback. No change to the book, search,
table, host or kernel. One diagnostic build; one documented mechanical
correction round allowed, stop on unexplained divergence. No speed retry.

## Correctness and price

* The new table is not a predicate for legal moves. Both fast consumers
  require empty `rk_pc`, excluding castles; all generated moves and
  pseudo-legal ordering hints reaching evaluation use empty-board
  geometry. Inspect both consumers and the producer. Origins use J's
  indices. Mirror the **origin** and the displacement. Recover reverse
  pointers from the published earlier row, not from old row pairing.
  Police accidental collisions at construction. Keep the disjoint
  promotion row, including captures onto the corner.
* Require identical host executable, book, assembly and network source;
  compare linked readout, make, picker, partition and both-view update
  with J (normalize relocation targets where appropriate). Boot both
  disks in interpreter, reconstruct the entire signed table against
  the D36 offsets, independent attacks and decoded J. Check all unused
  physical cells are zero; allow impossible logical accesses to alias.
  Check dense vectors by source index as well as bytes. Require the same
  60,448 + 60,448 interpreter update checks on the diagnostic as J.
  Check the actual tail on both disks. Write a nonzero pattern throughout
  it on the production disk in a **separate** short-test boot and require
  it intact through nine submissions. No change to measured boots.
* Full handoff vs SprintAD and all 299 JIT and interpreter submissions
  including the 96 second roots. Full 1,572,864-byte TT; ≥262,144 observed
  heap free **after** reservation and ≥32,768 stack slack. A bootable
  819,200-byte System 6 image with ≥4,096 installed bytes free (production
  only); ≤2,400 ticks through TT publication. Require summed ticks within
  ±0.05% of J on each ordinary, late and second workload on **both** cores.
  No speed claim. Retain a qualifying disk for memory experiments; keep
  J as the exact speed reference. No games, models or new teacher labels.

## Validation method

D36 found 27,022 impossible lookups that now alias live cells. D28's
all-pairs miss test would reject a correct disk. Is validating just the
union of archived demand enough? Before the new boot, freeze this check:
for each *physical target pointer word* (including zero row) in the new
directory, replace just that cell after boot by zero if nonzero, or by
the first valid vector if zero. A fault matters if it changes a required
lookup, including sign, fallback or directed source identity, even if
the arithmetic happened to agree. Compare detection by the three D28
traffic histograms pooled vs all promised inputs. Independently enumerate
both color views of all 60,448 diagnostic transactions on the host, respecting
first-view miss short circuit; require the resulting set of referenced
cells to agree with the exhaustive contract including promotion misses.
Use set differences, not thousands of guest boots. Report faults that
touch no required lookup separately. Keep the exhaustive address check
over traffic alone if it catches any additional harmful faults and the
two enumerations agree. This measures address coverage, not the probability
of a real bug. Diagnostic coverage includes both mirrors and all king
steps whether or not reached in the traffic. No deliberate guest fault in
the parity or timing runs.
