# P3 experiment log

## Backend before lock

Restored the selected P2a disk and matched 154,313 H64 ticks. Replayed
the entry counters against its full panel trace. The scan and window
tasks, language (including filters), scan templates and controls were
supplied by the operator. The experiment tests whether a proposer can
exploit this vocabulary autonomously. It cannot measure independent
discovery of the vocabulary or of the regions.

Z3 4.13.4 proved all eight control trees and rejected four deliberately
incorrect decisions. First preflight: 13,860 R and 14,400 W interpreter
cases passed. Link comparison failed in both (47 / 44 one-second
monitor samples, including guard startup). Moving the book changes
section addends for e.g. `LMP_IMP` and same-section JSR distances to
`check_time_slow`. The latter have **no** ELF relocation. Verify the
relocation first, then resolve section offsets by sized object and
offset; for JSR require disassembled instruction boundary, opcode
4eba and an exact known callee entry. Retain all other bytes. Applied
the same rule to both controls before running either timed panel.

RA1: 153,965 ticks, −348, all subsets faster. WA1: identical ticks
to parent and 32 fewer bytes. Both original no-book and production
disks reused after the link fix. Charge the first installation too.

RA2 reversed primary order: 153,776. RB1 / RB2 cost 152,803 / 153,036.
WB1 / WB2 cost 153,807 / 153,536. WA2 tied WA1. The two preferred
deterministic changes *also* save space: 233 and 161 H64 resource
bytes. Nine deliberately wrong contracts all produced concrete
counterexamples checked independently of Z3, including a hit beyond
the end of recorded history and a wrapping 32767 → −32768 window.
`measure` conflicted with an imported trials module. Renamed the
pricing module before lock. No new panel runs. Rebuilt the H112 input,
matching the disk and 177,290 panel ticks. Peak 76.4°C through lock.

Protocol SHA-256
`99c2d01f0fde003f1018e358bfbbe96f9c0a9a873b840afce420487f1b7c3c47`
before any proposals. First W request failed (`ModelNotFoundError`,
0.63 s). The second (16.52 s) gave WB1 exactly. Passed proof, charged
the cached measurement cost and recorded the rediscovery. No replay
for another sample; no AI improvement. Freeze WB2.

R had the same first transport error (0.63 s), then an 8.20 s
proposal passed automatically: high-word filter, with `h > p` sent
to the old routine instead of computing `min(h,p)`, and immediate
acceptance of the fifty-move rule. 152,777 ticks, +26 ticks saved
over RB1, **15 ticks worse** on the second subset and 39 bytes larger.
The proposal beats the fixed-ABI control but not the deterministic
contract gate. Freeze RC2, RB1 and RA2. The two successful calls
required zero operator ports. The two initial failures leave no
measured test here of refinement after a semantic counterexample.

After the decisions, `audit_contracts.py discovery` independently
reconstructed all nine installed H64 deltas and rechecked the proofs.
The filter domain of RC2 is a strict subset of RB1. On that domain
the first slot, count, step and primary field are identical for **all**
allowed words. On the panel RC2 routes 799 more horizon and 4,235
more AB calls to the old function directly, using 370,239 filters
instead of 375,273. No fifty-move hits. Both token and dollar fields
are null on both valid replies.

WB2 at H112: 176,500 panel ticks, 2,693,635 full (+0.46146%),
156,756 / 156,897 bytes. The unchanged window contract qualifies.

## Full tests, before joint

| Width | WB2 | RC2 | RB1 | RA2 |
|:--|--:|--:|--:|--:|
| H64 | 2,312,917 | 2,312,527 | 2,311,867 | 2,321,925 |
| H112 | 2,693,635 | 2,693,387 | 2,692,929 | diagnostic didn't fit |

H64 RA2 improves every subset but misses the aggregate cutoff
(+0.15095% throughput). The H112 panel cleared the cutoff, 176,813
ticks at 157,044 production bytes. `hcopy` reported `volume full`
installing the diagnostic; staging removed the failed build. No
diagnostic byte count inferred and no repair or retry. The full
R ordering reverses the panel ordering on **both** players: RB1
costs 660 / 458 fewer ticks and 39 / 38 fewer bytes than RC2.
Both qualify independently; this difference doesn't meet the bar
either way. Retain RC2 and WB2 as the predeclared joint test. Peak
76.8°C H64, 76.5°C H112 R, 76.8°C H112 W.

## Joint decision

RC2 + WB2 passed all incremental gates over both leaders. The same
generated hunks on H64 / H112 passed 28,260 interpreter cases per
width, with matching normalized production code. H64 panel 152,348,
full 2,305,996 (+0.84276%), 154,826 / 155,038 resource bytes.
H112 175,423, full 2,686,875 (+0.71421%), 156,685 / 156,826 bytes.
The total improvement is smaller than adding the two independent
deltas: 19,434 vs 25,416 ticks and 19,190 vs 25,108. Count 393.77 and
757.61 wall seconds for joint qualification. Peak 76.4°C. This does
not change the individual proposal attribution.

Sealed 54 evidence files and replayed the full decision including
failed attempts offline. Both joint trees extracted with `python3 -SB`.
All eight qualified combinations rebuilt independently; each UCI,
installed application and tournament disk matched. Peak 75.8°C.
