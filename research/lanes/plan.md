# Can the same lookups recognize new patterns?

06:29 UTC · 27 December 2026 · platform experiment before fitting a new first layer. [Readout-only fits](../readout/README.md) made visibly different judgments but failed to produce a convincing improvement in 4,096 games. The [attack graph](../revisit/README.md) supplies new observations, at a price. Is there a way to compute better observations with the arithmetic we are already paying for?

## A physical opening

The original 800 KiB HFS disk had almost no room for uncompressed weights. On the minimal image there is space for **both** the 458,752-byte table of final responses and the entire 172,032-byte input layer, with signed 16-bit piece-square increments. Each model needs 240 more bytes of biases. Both expanded arrays already exist in Mac RAM. If startup installs the input increments after the release decoder but before setting up precomputed move differences, the runtime can keep its accumulator operations, packed pairs and all acceleration tables. Per-model arithmetic bounds must be recomputed on *all* allowed pieces and scheduled subtotals. A trained table passing validation loss can still overflow on a strange position.

First require exact live bytes of the input increments, input biases, output table and biases, test both Max Plus cores, and match all 299 timing cases for H. Alter the increments and the input bias without changing a single output-table entry. Compare the changed guest to the incremental host; this catches missed refreshes and stale move differences. Confirm ordinary H on all 11,972 stored iteration traces. Leave production files untouched.

## Why change the inputs?

Each active lane computes a clipped integer sum of square features, followed by an arbitrary table lookup. The codebook used in the old disk was useful for space, but it is no longer compulsory. A different sum can identify a pattern that cannot be recovered from a given set of clipped outputs. For example, with `p` a single trigger bit and `x_i` six other Boolean features, the sum `64(p−1)+1+Σ2^i x_i` visits levels 1 through 64 when triggered and at most zero otherwise. Each bit may describe a disjoint set of piece codes on one square, or any set of mutually exclusive occurrences. One learned table can represent **every** function of those six inputs on active positions and skip every other position. With ordinary placement features counted additively, the trigger and bits must really be binary, or their extra values must be allowed for.

The interesting question is the return on a lane. Removing a useful learned feature to insert a clever but rarely relevant exact pattern could cost more than it buys. Test changes to the original hidden sums against changing only the table; compare judgments *within* the same tactical questions, not only along training distribution averages. Specify the concrete training designs and controls before fitting. No score or image in this setup is a strength claim.
