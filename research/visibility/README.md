# How much of a sliding attack fits in one addition?

27 December 2026 · representation study. The [board-graph experiments](../revisit/README.md) found that useful information about attacks is expensive to recompute on the Plus. Here is a different representation. Its entries are sums of **independent square contributions**, just like an incrementally updated network input. Yet they can determine exact visibility through intervening blockers.

## One target: seven cells need seven bits

Fix a target and look outward along one ray of length `n`. A cell is empty E, a relevant slider S, or a different occupied square B. We want one bit: is the **first occupied cell** S? The word “relevant” includes direction and color. A rook and queen qualify on a rank, a bishop and queen on a diagonal. The predicate concerns attacks along the ray, without testing pins or the legality of a king move.

Build an integer `Z` in `[0,2ⁿ−1]` by adding independently chosen cell weights. For the furthest cell give S one, B and E zero. For a cell with `m≥1` cells beyond it add:

| Cell | Contribution |
|---|---:|
| B | 0 |
| E | 2ᵐ⁻¹ |
| S | 2ᵐ |

**The high bit is the answer.** The suffix uses `[0,2ᵐ−1]`. A blocker leaves the result below `2ᵐ`. A slider takes it to or above `2ᵐ`. Empty shifts the range by half, so that its upper half and only its upper half sets the bit. This proves the claim inductively, with the correct bounds. Move the empty constants into the bias; the occupied increments are now signed powers of two except for the final cell. A move changes only the contributions at the changed squares.

**Optimality in this model.** Suppose a summary is any additive sum of functions of the individual cells, with an arbitrary decoder. Let the possible suffix sums be `T`. Prepending S and B gives translates of `T` that must be disjoint because they force opposite answers. Prepending E reduces the problem to the shorter ray, so `|T|≥2ⁿ⁻¹` by induction. Thus at least `2ⁿ` distinct sums are necessary. The argument allows nonlinear decoders and holds even for sums taken in an abelian group. It counts different **unclipped sums**; it does not lower-bound the number of different outputs after a sign test.

The same induction on the nearest remaining cell applies to any set of disjoint rays if the decoder must recover **all** first-hit bits. Concatenate their codes as adjacent bit fields. A total of `N` cells needs and suffices with `2ᴺ` sums. In particular, on any rank or file the two opposite directions together take exactly seven bits, irrespective of where the target sits.

**Condition on the target.** For target indicator `g` (for example, an opposing minor piece on that square) use `Z + 128(g−1)` for a code of at most seven bits. This lies between −128 and +127. A negative value can be skipped. On active positions any lookup of the ray answers with zero for the all-zero code is available in the existing 128-row readout. The constant moves into the bias and `g` is just another piece-square term. This gives an exact implementation of a gated slider relation, including blockers, with the existing hidden-sum instruction vocabulary. The input is expensive in **lanes** and may replace useful older features.

## Turn the question around: all targets on one line

An eight-square line admits 16 directed neighbor questions (two outward rays per target, including the empty ones). Can the same scalar answer all of them? For `k` different slider classes let each cell be a class, empty, or blocking. The decoder returns the class of the nearest slider, or zero if none is visible, in each direction at **each** target. Do not ask whether the target itself is occupied.

**Minimum number of distinct additive sums, for `n≥2`:**

```text
(k+1)² (k+2)ⁿ⁻².
```

*Construction.* At either end, empty and blocking are indistinguishable to every other target: there is nothing beyond the end. Use radix `k+1` at both endpoints and `k+2` in the interior. Ordinary mixed-radix encoding is additive and attains the count.

*Necessity.* Restrict the two endpoints to one representative of the collapsed state and the k slider classes. If two assignments have the same sum, replacing any common cells by the same new symbols preserves the equality. Different symbols at either endpoint are detected immediately at the adjacent target. Otherwise take the first differing interior cell `i` from the left. The entire prefix is common. Ask the target just to its right what it sees looking left. Two different slider classes, or a slider and a blocker, are always distinguishable. For a slider versus empty set the preceding cell to a non-slider in both assignments; for a blocker versus empty set it to a slider. In either case the answers differ, contradicting equality of the sums. So every assignment in the reduced product must have a distinct sum.

For one specified color and any appropriate slider this is **2,916** states on an eight-square line. For both colors separately it is **36,864**. A two-byte result giving a white mask and a black mask costs **73,728 bytes**. The state still fits a word; the 68000 needs an addressing plan to span the whole result table. Shorter lines can be padded with non-slider blockers, ignoring outputs at padded squares. A board has 16 orthogonal lines and 26 diagonals of length at least two. Each changed square belongs to at most four. A whole-board implementation must pay for the other lines' lookups, orientation, changing pieces and making use of the returned masks.

`python -B research/visibility/check.py` exhaustively checked 3,279 nonempty ray words, 17,496 two-ray arrangements, and all trinary and four-symbol words on lines of lengths two through eight. At length eight the 2,916 and 36,864 additive states map to just 1,220 and 23,859 different directional answer vectors. A lower bound based only on the number of output patterns would miss the extra cost of making the state update additive. Separately allocating 7-bit fields per target to recover all the relevant attack bits of one color would require 228 fields: three at each of 28 edge squares, four at each other square, already more than one H112 view.

## Scope

These counts assume arbitrary patterns of cells and the full requested outputs. Board legality, restricting the number of pieces, asking only about one occupied victim, distinguishing queens from rooks, or asking about the **maximum loss** instead all change the problem. The theorems imply neither a minimum cost of evaluating chess nor that this representation beats scanning the board. The nearest practical test is whether a few selectively invoked summaries can replace enough of the existing [attack computation](../revisit/guard.S) at less cost.
