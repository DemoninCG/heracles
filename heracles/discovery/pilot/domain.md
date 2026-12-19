# D15b · Correct the input contract, not the failed submissions

[D15](partition.md) failed. The D14 Q packet explicitly promised no
captures or promotions. That was my mistake. In `engine/movegen.c:417–471`
the producer emits **underpromotions**, including captures, and at
`engine/search.c:870–887` a last-rank destination is not a normal
seventh-rank special. It can reach this consumer. A black pawn on e3
in the third ordinary root was the first witness. The 9 short submissions,
perft, book, integer and resource gates did not expose this.

| Failed port | First discrepancy, zero based | Actual vs required, same node cap |
|---|---|---|
| H | ordinary 2 | e3e2 **57** vs **62**, depth 12 |
| W | late 10 | f4b4 **67** vs **62**, depth 11 |
| J | late 10 | f4b4 **67** vs **62**, depth 11 |

The W/J ordinary ticks 707,505/707,559 are **invalid** for selection.
The C control passed 203 but saved only 346 ordinary ticks. Don't give
any author credit or blame for a different contract. Report D14b both
as commissioned and as a separate screen for real integration. Add a
producer check to future inventory creation. Wrong common facts can
correlate failures of every author, reviewer and test.

## Follow-up lock after those failures, before any repair

One domain correction for each. No instruction scheduling changes. W2
and J2: keep the same byte budget, lookup and null fallback. Also fill
aliases with flag bit 7 set at destination ranks 0 and 7. Doubling the
raw word already removes capture bit 15. Before doubling, the largest
reachable physical index for a promotion, `((m & 32767) ^ 16384)`, is
at most `0x4fff` (rank zero) or `0x3fff` (rank seven). Other moves
remain bounded by `0x7f7f`. H2: two private full byte lookup arrays,
clear the doubled source index's high byte each step (255*2 can be 510).
Leave C unchanged. Preserve originals and failed records.

Require mechanical enumeration of the entire ordinary 14-bit domain
plus **all** from squares, destinations on either end rank, four subtypes
and both capture values with the promotion bit set. Compare unique
history entries, all lengths, mixtures, guard words and forced null
fallback; re-run full handoff. Compare W2 and J2 against H2 by D15's
0.25% incremental threshold and no late regression. Prefer simpler W2
unless J2 beats it by at least another 0.05% of stock on ordinary with
no late loss. Require >0.25% over stock and no late loss for whichever
is preferred; interpreter all 203 before use. No credit for reaching
this result without assistance. This rescue is not part of D14.
