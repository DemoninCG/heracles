# P8 laboratory log

## Routing before Mac builds

A first pass over all 19 typed assembly symbols nominated nothing.
Three problems: objdump's `%fp` means A6 (a saved-register range
was undercounted); a balanced temporary push is not the end of a
frame; C `return f(...)` isn't a declaration. A fourth trap: the
assembler uses a shared make body and public entry stubs. Do not
attribute both the body and all calls to each stub.

After repair, five search-side cuts have complete *executed* stack
prefixes and argument consumers in this restricted grammar:

| cut | removable-clock feature | linked symbol gross clocks |
|:--|--:|--:|
| make_move_search | 119,808,376 | 160,795,452 |
| unmake_move | 47,375,176 | 752,750,592 |
| see_ge | 39,551,148 | 767,880,034 |
| n1_gen | 16,876,428 | 846,666,892 |
| movegen_tactical_q | 6,081,604 | 51,979,392 |

`make_move_fast` also contains 2,945,715,228 clocks; counting it
on the shared make entry moves make to the top under gross as well.
So test *both* symbol-gross and shared-gross orders. The leading
removable scores correspond to about 968, 383 and 320 panel ticks;
the gate is 309. The first and third look promising enough even
after charging glue, but compiler reallocation could swamp the
predictions. The feature is not an upper bound.

## Synthesis and interpreter control

Seven H64 players: four distinct nominations across the three
top-three lists, an extra make that retains the predicate stack
slot, and the top two and top three removable cuts together.
The generator chose A0/D0/A1/D1 for make, A0/A1 for undo,
A0/D0/D1 for SEE and A1/A0/D0 for the generator. For make it found
that all operations consuming D4, including the out-of-line paths,
observe only the word and sign. Pack the low-word check predicate
using `TST.W; SNE; SWAP` before writing the move. Test bit 16
instead of the stack. A forced 256 distinguishes low-bit and
nonzero semantics. The dominated Undo store exposes the other
move byte. For N1 find two otherwise unused saved address registers
for the initial moves pointer and the late signed-word compare.

Six bit-vector checks passed. Separate no-book interpreter preflight:
6,403 paired calls each for the stack and internal transports, full
state, dirty registers, both propagated/forced child results zero;
5,135 SEE threshold comparisons for internal transport; generator
44 empty / 1 singleton / 83 longer outputs. These are verification
cases, not prices. Peak 76.2°C. Locked the six implementation/plan
files, routing and design before the production builds:
`e9e95d2466047d7601965dedc00d42714b759adc7ae0c15e040a93f5c96f62ab`.

First results: the symbol-gross leader `n1_gen` cut 308 ticks and
won each subset but missed by one (154,005). It shrank the installed
player by 227 bytes. `glue` saved 369 ticks despite retaining the
stack predicate and all padding. 155,155 installed. Peak 75.2°C.

## Selection

| H64 | Panel | Saved | Installed | AB / Q code bytes |
|:--|--:|--:|--:|--:|
| make | 153,567 | 746 | 155,121 | 10,192 / 3,858 |
| undo | 152,963 | 1,350 | 154,899 | 10,132 / 3,726 |
| SEE | 154,062 | 251 | 155,055 | 10,368 / 3,636 |
| N1 | 154,005 | 308 | 154,831 | 10,036 / 3,768 |
| make glue | 153,944 | 369 | 155,155 | 10,202 / 3,908 |
| make + undo | 151,741 | 2,572 | 154,930 | 10,132 / 3,746 |
| make + undo + SEE | 151,174 | 3,139 | 154,766 | 10,112 / 3,586 |

No failed production builds. The internal make transformation saved
377 ticks over the stack variant and won each subset. The best
individual was **undo**, saving over three times the ranking estimate.
Regret after 1 / 2 / 3 nominations: estimated removal 604 / 0 / 0,
symbol-gross 1,042 / 1,042 / 0, shared-gross 604 / 604 / 604. Gross
symbol and shared body each miss a different side of this problem.
No inference about independent region discovery from four trials.

Make + undo beat additivity by 476 ticks; all three by **792**.
SEE failed alone but cleared the incremental panel gate in context.
Freeze `unmake_move` and `three` (hunks `fe6c0b9a…`, `7d59ce00…`).
Selection replayed from the H64 recording and seven linked players.
Peak 75.5°C on both screening and preflight.

H64 full undo 674,031 / 908,091 / 723,856 = 2,305,978 (+0.84355%).
All three 667,228 / 897,574 / 715,980 = 2,280,782 (+1.95757%).
Both cleared the baseline; the combination beat undo on both gates.
Peak 76.2°C. The first H112 diagnostic stopped **before compilation**:
the H64 call line numbers fail a substitution assertion. First
inspection also lacked `init()` for the build directory. With the
same site finder, expressions and complete rewrite reports match;
H112 search lines move by 6 or 9 and assembly by −859. The normalized
patch hashes match both frozen choices. Apply the *actual H64 patches*
with Git for transfer, and independently rederive them with line
relocation at audit. No edits to protocol, price or program.

H112 unchanged transfer passed, including the incremental gates.
Undo panel 175,964; full 790,959 / 1,045,302 / 850,468 = 2,686,729
(+0.71961% vs lean), 146,544 / 146,685 bytes. All three panel
174,238; full 784,141 / 1,034,961 / 842,599 = 2,661,701
(+1.66668% vs lean), 146,412 / 146,553 bytes. Both matched P2a
and lean submissions and repeated the linked interpreter witness.
Peak 76.2°C.

## P8b · Disjoint PC measurements (after selection)

All five alternate profiles match P6's independent 187,801 / 337,096 /
235,702 SEE calls at the common entry. No unclassified PCs. Every
executed opcode matched the ELF. Peak 76.2°C. Positive numbers are
saved clocks; the surplus subtracts *each* individual saving.

| H64 vs P2a | AB | Q | root | make/undo/SEE kernels | other | total |
|:--|--:|--:|--:|--:|--:|--:|
| make | 53,864,644 | −40,132,414 | 0 | 77,502,508 | 0 | 91,234,738 |
| undo | 128,029,826 | 5,463,064 | 384 | 31,888,320 | 0 | 165,381,594 |
| SEE | −3,382,356 | 6,211,842 | 0 | 27,381,564 | 0 | 30,211,050 |
| two | 202,420,770 | 2,976,306 | 384 | 109,390,828 | 0 | 314,788,288 |
| three | 234,812,794 | 12,911,562 | 384 | 136,772,392 | 0 | 384,497,132 |
| two surplus | 20,526,300 | 37,645,656 | 0 | 0 | 0 | 58,171,956 |
| three surplus | 56,300,680 | 41,369,070 | 0 | 0 | 0 | 97,669,750 |

The interaction is 32,677,716 / 42,939,092 / 22,052,942 across
subsets, about 789.4 tick-equivalents in the measured engine span
vs 792 stock panel ticks. No differential correction from the five
exceptional branch opcodes. **Reject direct spill-copy reduction**:
AB loses 114,669,664 in those copies, Q saves 102,922,152, net
−11,747,512. Other frame operands save 263,505,252, but that is a
gross term offset by worse prices elsewhere. The motion is large
and in opposite directions. Retain the caller as a group.

Sealed 32 P8a records (`76da1b0a…`) and seven P8b files (`c44c8a33…`).
Replayed both offline, restored all four trees with site packages
disabled and independently matched all four executables, applications,
linked interfaces and tournament disks after replacing only HFS dates.
Peak 75.8°C in rebuild and profile replay.
