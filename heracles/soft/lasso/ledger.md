# Lasso pilot ledger

[Protocol and additions](plan.md) · [measurements](README.md) ·
[requests](evidence/requests/) · [decision replay](archive.py)

## Setup and attribution

The experimenter chose the regions, preconditions and controls; the
stateless author received one packet at a time, with no tools or chat
history. Every proposal was read and ported into a generator. No
response was compiled directly. This tests AI-assisted design, not
unattended compilation. There is one sample per condition. Neither
the amounts of design work nor the wall times are matched.

All requests used `openai/gpt-6.3-astra`, medium. `[name].txt` contains
the exact prompt and `[name].json` the response, start time, elapsed
seconds and SHA-256 of the submitted request body. The endpoint did not
report token counts or dollar costs. The first F request returned
`ModelNotFoundError` after 1.090 s. Its reissue sent the **same bytes**.
The nine successes plus the failed transport sum to 705.114 request
seconds; some ran concurrently. Build, interpreter and panel wall times
are separate in the panel records. They include waits under a shared
CPU limit. The 19 timed H64 proposals and controls recorded 557 seconds
building, 894 checking and 517 timing, summed across jobs. Those sums
exclude the failed M run, extra regressions, full qualification, later
ABI tests and design time. Only emulated guest ticks price the player.

| Request | Seconds | Credit and implementation notes |
|:--|--:|:--|
| [R](evidence/requests/R.json) | 44.573 | Rediscovered the register entry; additionally proved that the legality path can omit one zero fill. Keep the other fill: discovery may leave `$8008` in D1. |
| [M](evidence/requests/M.json) | 81.138 | Inverted selector, per-color pawn prefix, caller-owned scan, one-hot slider test and king-first peel. The peel failed. |
| [F](evidence/requests/F-reissue.json) | 85.946 | Same invalid peel. Different control flow: tag the continuation in the upper word of the loop counter and branch to the appropriate return path. |
| [cold](evidence/requests/cold.json) | 68.337 | Plain residual request *with M supplied*. Test exposure through the vacated square on ordinary own-king requests. Failed a composed-caller test. |
| [directed](evidence/requests/directed.json) | 122.398 | Same parent, plus a price breakdown and request for a new encoding. Geometry class OR piece indexes a byte meaning miss, hit or signed step. |
| [repair](evidence/requests/repair.json) | 108.108 | Supplied the list counterexample, generic loop and SWAP fallback. The new answer saved D2 in A1, used PC-indexed piece bits and restored the geometry base only after a blocked slider. |
| [assigned](evidence/requests/assigned.json) | 39.582 | Rediscovered the L2 shared-core control exactly. One timed installation serves both. |
| [open](evidence/requests/open.json) | 94.034 | Chose the same edge without being assigned it. Reused live decoded squares, cloned the rollback continuation and simplified the public decoder. |
| [compact](evidence/requests/compact.json) | 59.908 | Given `open`, smaller space and a dead A2. Replaced duplicate code with a return address in A0. The operator's contemporaneous merge also used A0. The answer additionally changed mask construction, header accesses and exit placement. |

## L0: price the cut

Rebuilt the two accepted `p1-joined` [disks](evidence/baselines.json) from sealed source. After
restoring the five HFS dates both hashes matched. N1's H64 and H112
panels reproduced 161,070 and 183,715 ticks. The [observer](count.c)
inserts counters into a separate host tree. It models the assembly's
direct-check shortcut rather than pricing C's more conservative call,
and counts rejected children before they are undone. All 16 H64
development searches retained their iteration and submission traces.
Three source paths became seven linked calls; both attack calls pushed
D1/D6/A5. [Linked windows, counts and bounds](evidence/traffic.json).

There were 1,576,426 makes, of which 1,465,974 were in main search.
641,057 calls started in check; 579,932 moves were rejected. Make
requested 1,208,530 own-king and 253,947 enemy-king tests. There were
76,076 immediate pawn hits. The 1,386,401 deeper requests visited
3,633,341 listed pieces and took 1,276,593 ray steps.

Even if every caller delivered both squares and the moving piece for
free, eliminating those loads and masks would remove at most 0.5221%
of H64 panel clocks. Attack arguments alone priced at 0.6751%, and the
five-register save/restore pair after pawn misses at 0.6957%. That
decided which experiment to run first. The caller-decode hypothesis
has **not** been falsified or fully costed.

## L1: permission and failure

The operator's [bounded allocator](allocate.py) chooses three distinct
registers and independent spill, upper-word or free policies, plus
spilling versus remaking A2. It holds the loop, inputs and outputs fixed.
The pure operator clone is built from the N1 instructions with register
renaming, including both original exhaustion paths. Of 1,632 assignments
18 tied at 19,063,160 varying clocks. The deterministic tie break picked
D0/D2/D7, borrowing D2's upper half with two SWAPs, rebuilding A2 only
at the next consumer. Move the save to the two prefix arms when the
counter itself is borrowed. This is enumeration in a selected template,
not an automatic discovery of the loop. [Histogram](evidence/allocation.json).

`M` failed the first interpreter comparison on
`7k/8/5N2/8/8/8/8/K6R w - - 0 1`. `F` passed 5,100 comparisons
and was timed **before** the smaller witness was found. The packet
overstated a list invariant: king first and nonempty can hold on input
but fail after a pseudo-capture in a loaded position. With white Ka1,
Rh1 and black Kh8, Nc2, trying Rxh8 leaves a knight on c2 checking a1.
Both proposals accepted the move; N1 rejected it. With a black knight
on a2 they did the opposite. The forced-check version fails too.
The minimal bare-king probe itself returned the same integer, so do
not attribute the first failure to that return alone.
[M witness](evidence/witness-M.json) · [F witness](evidence/witness-F.json).

The operator removed the peel and entered the list through DBRA for
`safeM`, `safeF`, `M-opt` and the residuals. `safeM` keeps M's stack
save. `M-opt` uses the allocator. `repair` has a distinct entry test
for an empty list and uses the author’s PC-relative table. Its 415-tick
gain over `safeM` clears the rule; its 231-tick gain over `M-opt` alone
does **not**. These are alternative implementations, not three additive
changes. The complete repair competes against N1 and `alloc`.

## The second request and the caller above make

Both residuals beat the same repaired M on every subset. The 512-byte
directed tables went into code space, rather than assuming free RAM
initialization. The adapter uses a PC-relative LEA and starts D1 at −1
without the king peel. A blocked slider must restore its high byte to
`$FF` for the next response index. The operator packed the combination
by removing unreachable geometry ends and overlaying compatible live
bytes of the exposure and response tables. The 658 aligned bytes became
462; the installed resource shrank by 192 bytes. The [independent
Cartesian check](tables.py) compared 65,536 square/piece combinations,
14,448 step advances and 1,024 sentinel exits. The packed and unpacked
programs tied at 157,567 ticks, only 312 better than `cold-opt`.
316 were required. The [first freeze](evidence/decision.json) selected
`cold-opt`.

**Retracted for general use.** Recomputing `in_check` for each child
hid a difference. Load `7k/8/5n2/8/8/8/2P5/K6R w - - 0 1`, play
`c2c3`, then try `f6e4`. The rook already attacks h8. Neither moved
piece nor discovery requests a full check after `c2c3`, so both
assemblies return 1. Search passes false to the next make. The new
ray test finds no newly exposed attack; N1's ordinary aligned scan
finds the old one. Child returns **1 versus 0**. Forcing the check
flag yields 0 versus 0. The [two-ply interpreter test](cascade.py)
compares against a second linked copy of the original. This is a
loaded-position API regression, not a claim about a legal game.

Exclude the entire exposure family. Reserve 100 resource bytes for
the follow-on change inside the 536 bytes available on the wider
memory-diagnostic disk. The directed arm alone grew the installed
resource by 606 bytes. The [pre-transfer fallback](evidence/safe.json)
therefore picked `repair`. It changes how a question is answered,
without relying on `in_chk` being an exact summary of the position.
Keep the initial winner's ordinary suite results as negative evidence:
even exact traces on this workload would not prove the API.

## L2: choosing a region and joining two answers

The original rollback is a separate public routine. The shared
control pays a BSR/RTS on every successful move's later unmake. That
costs 34 clocks × 996,494 calls; it is not free to eliminate the
nested frame on 579,932 rejections. The `assigned` answer budgeted
both costs. It predicted 57.75 million clocks saved and delivered
474 ticks. The `open` answer predicted 145.34 million and delivered
1,186 ticks. Its 390 extra linked bytes fit in isolation. It consumes
A2 as the list base, which is **false** at the new rejection edge.

The compaction request stated both constraints and included `open`.
`compact` and the operator's `merged` independently use a shared tail
with no nested return address on the stack. After the board header has
been restored, the sole remaining use of the board pointer is to
recreate the squares pointer on promotion. That address is also
`A4−192`. This frees A0 for a continuation chosen by the two producers.
The public entry decodes the move from Undo. The private entry restores
through A5, reuses the two decoded squares, recomputes the lists and
inherits make's frame. Both use the full packed move in D3, so the
castle test moves from bit 3 of the high byte to bit 11 of the word.
All exits jump through A0. The clone and control are distinct baselines;
neither is installed in the combined candidate.

`compact` predicted 132,077,400 clocks and 38 linked bytes. It saved
1,079 ticks (about 133.5 million clocks) over N1, 605 over `shared`, and just 84
over `merged`. The last difference is below threshold. The useful
discovery is the common mechanism; the result does not show that a
model beats an informed operator. [Size and selection](evidence/rollback.json).

## What survived transfer

The [frozen join](evidence/joint.json) reuses only the low byte of D1
to select the attacker. The legality edge supplies `us*16`, the check
edge supplies the new side to move, and either encoding is zero for
black attackers. The scanner returns a Boolean in D0 with a matching
zero flag. It restores D2, so rollback can reuse both squares. On a
legal search move, the second question remakes A2 just before reading
the enemy list. Fast make can return directly. No additional state is
carried across moves.

The H64 decision transferred to H112 without another request or tuning.
On the [full suites](README.md#full-suites), total savings were 53,870
and 53,152 ticks. The predeclared controls installed together saved
35,573 and 35,040. Their difference from the AI-assisted result was
18,297 and 18,112 ticks. The H112 percentage is smaller mainly because
the same fixed searches take longer with the wider network.

This comparison measures changing the template **and** its wiring.
The operator chose the opportunity, wrote the generators and supplied
the failing conditions. The automatic part of L1 solved a small
allocation problem. L2's assigned author duplicated the simple control,
and its compact answer shared the operator merge's key idea. The results
justify testing the design loop on other regions. They don't identify
the separate causal value of a model or of unrestricted permission.
