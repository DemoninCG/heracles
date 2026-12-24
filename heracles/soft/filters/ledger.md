# P21 laboratory log

## Intervention choice

The H64 P19b profile rules out a simple shift-to-byte replacement
in the non-pawn cut as a standalone step. The remaining pawn region
between offsets 58 and 470 in `n1_gen` costs **134,324,934** clocks.
The original makes 889,971 pawn visits, 41 times as many diagonal
probes as enemy contacts. Change the exits, not just the stores.
Preselection, grammar and assignment of available registers come
from the operator. The economics of this cut say nothing yet about
the separate `movegen_tactical_q` body for high thresholds.

`traffic21.py` matched all H64 submissions and the P19b counts
on the independent input, `f687c7b7…`, peak 68.5°C. There were
303,060 nonempty calls, 5,196 promotion iterations and 2,653 returns
to a nonempty loop after one. 875 iterations have an EP coordinate,
169 empty EP contacts. Omitting the exception path changes the list.

## Decisions before guest timing

Both colors chose a signed positive test of the EP byte. Zero
(`a1`) and `0x80` may both take the fast path: neither can be a
real **ordinary** target. An ordinary black pawn that could land on
`a1` would instead be in the promotion handler. Directing both
paths to the fast clone loses en passant for White from 51 to 66
and Black from 67 to 50. At the common handler, the old assembly
never consults EP. Run the entry code again on a nonfinal promotion.

On the fast White clone one bit in memory alone identifies the
opposing pieces. Testing bit 3 also rejects the negative sentinel.
An inverted test for Black would accept both the sentinel and empty.
The threshold for White can be any byte in 88–96. Selecting **91**
also provides **3** modulo eight, so one `MOVEQ` serves both tests.
This would be incorrect on a register operand (modulo 32).

P19b and the host instruction interpreter agreed on opcode, hits
and clocks at every old PC on each subset. Before timing:

| Mode | Change, text bytes | Clocks | Forecast ticks saved |
|:--|--:|--:|--:|
| old | 0 | 134,324,934 | 0 |
| `bytes` | −16 | 133,347,490 | 7.900 |
| `flat` | −66 | 112,315,878 | 177.883 |
| `split` | +38 | 86,389,304 | 387.428 |
| fixed tests, model only | +94 | 91,191,674 | 348.614 |
| fixed fast tests, model only | +60 | 91,187,442 | 348.648 |

The fully fixed control exceeded the 64-byte allowance. Retaining
only the cold specialized tests makes the fixed fast control fit.
Both already predict a pass against P19. Credit the opportunity
to the loop split, not to the last 39 ticks of predicate choice.
The best split layout starts with White, ends with hot Black.

Host checker: 15,419,040 cases per program on the old loop plus
three compiled plans. Every real origin, including unusual back-rank
pawns, every real EP coordinate or none, all possible piece codes at
real reads and the forced sentinel elsewhere. Cross both DBRA exits
with entry, ordinary and promotion continuations. Check read order
and exact move bytes. No assumption of a legal EP field. Guard peak
75.2°C. Plan `ab25a685…`. The three H64 no-book disks matched
the independent encoder and the rebased original generator. Each
passed 3,072 multi-pawn comparisons, 2,560 P19 synthetic lists,
and the inherited N1 Q, score and return tests. Peak 76.2°C.

## Stock H64 screen

Frozen protocol
`3b67e3b0e7f06905c5954f1f02765c11adba84d4782df19d5003b6b6b3ffab95`.
The host executable and submission hashes matched P19 for every
arm. The old-PC forecast got the order right.

| Arm | Ordinary | Late | Second | Total | Saved | Saved − forecast | Installed |
|:--|--:|--:|--:|--:|--:|--:|--:|
| P19 | 40,434 | 59,774 | 42,464 | 142,672 | — | — | 156,896 |
| `bytes` | 40,434 | 59,772 | 42,459 | 142,665 | 7 | −0.900 | 156,864 |
| `flat` | 40,407 | 59,728 | 42,359 | 142,494 | 178 | +0.117 | 156,832 |
| `split` | 40,371 | 59,661 | 42,249 | 142,281 | 391 | +3.572 | 156,928 |

`bytes` tied ordinary. `flat` improved every subset but fell short of
the 286 aggregate ticks required over P19. Only `split` advances.
Its 213 ticks over `flat` also miss the 285-tick **incremental** gate.
The new permission made the difference to qualification, but that
is not evidence that its isolated gain met the same bar. No controls
qualify for full or transfer. The largest residual is under four
ticks, versus 105 ticks of slack on the decision over P19.

## Qualification and transfer

H64 `split` saved **8,505** full ticks (3,854 / 1,283 / 3,368).
The unchanged H112 source hunk passed the independent guest tests,
then ran the panel in [46,623, 67,686, 49,530], saving **402**
ticks, 329 required. Full savings **8,439** (3,803 / 1,284 / 3,352).
Both widths passed; see [resources and absolute prices](README.md).
Each installed image grew 32 bytes. The extra 38 text bytes do not
predict the installed delta exactly.

H64 stock screens 171.84 s, qualification 202.22 s. H112 screen
including guest challenge 51.14 s, qualification 177.19 s.
Campaign peak 76.0°C over 643 readings. These times exclude the
initial H64 guest preflight, offline proofs and archive work.

## Archive and independent rebuild

Sealed [18 records](evidence/hashes.json), manifest
`dd98c1cb2e0a283e802c6d273ad227a946f03bbf1b3c9d0efe62d681d01e754e`.
Offline replay regenerated the four instruction checks, the layout
choices, all screen decisions and both full qualifications. Two
fresh `python3 -SB` extractions and builds matched the UCI,
application, linked contracts and full disk hashes after the five
HFS date fields were restored. Rebuild peak 60.1°C. A separate
comparison of the W2, P2a, P19, P20 and P21 records matched all
six JIT trace hashes, search counts and node totals within each
width, on the same Max Plus and ROM. The original W2 records keep
their JIT data under `plus`, unlike the later records.
