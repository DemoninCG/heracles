# P9 laboratory log

Design fixed before P9 builds. Masks are ordered AB then Q; e.g.
`25` calls only undo privately in AB, but only make and SEE privately
in Q. Keep all the adapters in every case. This prevents a caller's
decision to retain its stack ABI from changing which *callee*
instructions a different caller executes.

H64 source-only dry run on P7c and the P8 H64 winner: `00`, `25`
and `77` match an independent splice and both native expansions.
AB/Q/root site counts 1/2/0 make, 1/3/1 undo and 4/2/0 SEE. The
four AB expressions include one repeated in the fallback loop.
P8 linked dry run: Q has four private make calls vs six public ones
when GCC duplicates continuations. Count executed calls instead of
assuming identical static sites. The assembler prints `move.l` to
an address register as `moveal`. The short reference uses the same
4 + 6 + 6 positions at 12,800 / 12,800 / 8,192 nodes per search.

The first short preflight hit an import-name collision (`measure`
also names a guest driver). On the P8 disk the next stopped with 71
unattributed public undo calls in ordinary. GCC hoists that entry to
A4 in `move_from_str` and in an inlined loop in `search_go`. On the
P8 PC trace the two `jsr %a4@` sites account for exactly 71 / 3,812 /
174 public reloads, including 3,700 in the late subset's move parser.
Require the matching LEAs, separate these from the root's private
direct call and reconcile all common entries and public pad loads.

## Forecast locked

Protocol `c925d4ed…` fixes the code, observer and pilot traces.
The integrated H64 diagnostic repeated all 6,403 move transitions
and 5,135 SEE comparisons. Eight symmetric builds reproduced the
call-site counts after expanding both versions of the generated loop.

| Private mask | AB clocks | Q clocks |
|:--|--:|--:|
| 0 | 595,166,854 | 106,160,604 |
| 1 | 607,136,324 | 110,278,478 |
| 2 | 588,151,184 | 105,343,488 |
| 3 | 578,884,126 | 103,342,920 |
| 4 | 592,838,516 | 105,079,070 |
| 5 | 576,357,710 | 109,353,430 |
| 6 | 590,211,406 | 104,496,978 |
| 7 | 562,500,914 | 102,409,668 |

The rest costs exactly 1,423,660,834 for each diagonal. After P7,
make alone now loses even in AB. Adding the three individual prices
picks `66`; grouping all choices in a caller picks **`77`**, also the
zero-search rule. Best/worst mixed predictions `73` / `15`. Challenge
these and the fixed `25` / `52` before any stock prices. The group
method can beat the individual prices here but cannot beat the
zero-search nomination on this choice alone.

## Pilot challenges

All four `73` / `15` / `25` / `52` matched both caller signatures
and **every subset's exact caller prices**, with zero residual in
the rest of the engine as well. Installed-byte errors (actual less
predicted) −21 / −15 / −4 / −17. Diagonals 0 / −10 / +10 / −22 /
+11 / +1 / −27 / −26. A local byte price is unsuitable for hard
admission. Initial builds, oracle, observations and checks 678.53 s
wall. Replaying all 12 profiles from scratch against ELF and both
source paths passed, peak 76.2°C.

## P9c · Unity object experiment

See [separate protocol](objects.md). Training on diagonals recovered
all machine code but failed relocation ordering even on `00`. ELF
lists the references in two passes. Require disjoint relocation fields
and sort by offset. The symbol map also differed: the public or
private make/SEE import disappears when unreferenced. Recover the set
from the actual target list. First inspection command also forgot to
set the private lab path. No new programs entered the player race.

Fixed object method `68d2237b…`, predictions `6c04d1be…`. The
separate binutils check agrees on all the `00` text, sized functions
and 949 references. Recompile `00` as a byte-for-byte toolchain
control, excluded from the cost of the 52 new programs.

## Stock panel freeze

| AB/Q | Short engine clocks | Stock ticks | Installed bytes | All parents |
|:--|--:|--:|--:|:--|
| 77 | 2,088,571,416 | 145,123 | 154,906 | pass |
| 73 | 2,089,504,668 | 145,171 | 154,973 | pass |
| 52 | 2,105,362,032 | 146,249 | 155,043 | pass |
| 33 | 2,105,887,880 | 146,411 | 155,420 | pass |
| 55 | 2,109,371,974 | 146,480 | 155,103 | pass |
| 22 | 2,117,155,506 | 147,132 | 155,426 | pass |
| 66 | 2,118,369,218 | 147,218 | 155,385 | pass |
| 25 | 2,121,165,448 | 147,360 | 155,454 | fail |
| 44 | 2,121,578,420 | 147,384 | 155,141 | fail |
| 00 | 2,124,988,292 | 147,656 | 155,304 | fail |
| 15 | 2,140,150,588 | 148,774 | 155,443 | fail |
| 11 | 2,141,075,636 | 148,821 | 155,510 | fail |

Order agreed on all 66 measured pairs. Twelve screens cost another
364.07 s wall. On both the eight and twelve choices, additive `66`
lost **2,095** ticks to `77` (41,129 / 60,761 / 43,233). Grouped
and uniform both have zero regret. Freeze **77** for P9a only. The
P9b optimizer did not improve on the zero-choice rule.

All panel signatures, live tables and submissions replayed; peak
75.6°C. H64 `77` full 647,667 / 862,500 / 694,516 = **2,204,683**,
throughput +5.47684% over P2a, +1.54961% over P7c, +3.45170% over P8.
154,906 / 155,118 bytes, heap 166,372, stack ≥34,316, startup 1,680.
Charging the common parent once predicted 144,406 / 2,194,199 ticks:
actual minus predicted **+717 / +10,484**, despite the exact
within-P9b clock factorization. Both installed sizes beat prediction
by 74 bytes.

H112 `77` panel 47,386 / 68,823 / 50,533 = **166,742**. Full
756,421 / 990,342 / 812,454 = **2,559,217**, +5.73801% over P2a,
+1.32818% over P7c, +4.00451% over P8. Prediction residuals +683 /
+10,371 ticks, −72 bytes on both images. 153,868 / 153,977 bytes,
heap 220,448, stack ≥33,720, startup 2,160. Both widths retained
5,599 diagnostic cases and reran 28,260 each. Trials peaked at 76.9°C.
Compared to W2, full throughput improved 12.92286% / 13.18134%.

### Object outcomes

All 56 off-diagonals missed text **and** relocations by literal
concatenation. All 56 matched both by rebasing. Both methods got
all function maps, non-code data and sizes right. The 52 unseen
unity compiles took 199.926 s CPU excluding the matching `00` control.
Partition/import setup cost 63.748 ms CPU and joining all 64 choices
84.861 ms literal, 114.256 ms rebased, excluding fingerprints, ELF
I/O, and the eight compiles. Peak 76.6°C. Cross-checked all 64 real
objects with binutils; manifest `6899f5a1…`, peak 67.8°C.
Next: [materialize the predicted objects](relink.md).

## P9d · Linked disk outcomes

On the diagonals, throw away GCC's temporary labels, sort the named
symbols, insert section symbols, regenerate all three tables (symbols,
strings, relocations) and rebuild the ELF. Use the original object
order, Rez, hcopy and boot name. Only the two companion objects and
the common resource are mounted with the new unity object; there is
no C or assembler input. All eight diagonal disks matched. P9 and
P9c both replayed offline; P9's 90-record manifest `503a3d3f…`,
both fresh source extractions and rebuilds passed. Peak 76.5°C.

Protocol `7697d14e…` fixed every generated object before mixed links.
All **64 distinct applications** reproduced, all 64 installed images
matched the originals through the same pipeline after masking just
five HFS dates, including all 12 previously timed disks. Costs for
64 choices: setup 76.804, joins 97.680, ELF writing 102.724, parser
and forecast validation 225.815 ms process CPU. I/O and binutils
checks 534.907 ms **parent** CPU (excludes child binutils CPU).
Link, Rez and install 5.621 s user + system CPU for emitted objects,
5.612 s for compiler objects. Peak 76.2°C. No new guest timings.

P9b predicted 6/64 sizes exactly; actual minus predicted −27 to +17
bytes. 118 false fits and 590 false rejections in 45,312 candidate
× cap decisions (154,906…155,613). `77` is both predicted fastest
and actually smallest. The approximate rule missed the entire
feasible set at 26 caps and nominated the right program at the other
682; no infeasible winner. This is an unusually easy frontier.
Independent byte comparisons restored only the five dates on each
disk and verified the original 12 again. Manifest `0c7c9dfb…`.
Offline re-emission, table validation and all cap decisions replayed;
peak 72.8°C.
