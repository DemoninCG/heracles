# Heracles discovery log · 17 December 2026

*The raw data of these experiments (files over 100 KB) was removed on 2026-12-25; reports, scripts and small result files stay. Links to a missing file point to it in commit `bb20b45`: `git checkout bb20b45 -- heracles/discovery` brings everything back.*

**[X01: the exact port to original 3.2](release32/README.md)** scored
**56.64% (+46.4 Elo, paired 95% +33.5 to +59.4)** against shipped 3.2
in 2,048 games at 60+1. All 271,010 submissions matched stock C at the
observed stops. Speed work is paused. The D-series results below are
against the earlier repaired baseline and have their own game budgets.

**Accepted D-series disk: `d63-D`.** Against SprintAD it uses **10.44–12.00%
less search time** in Max Plus. It matched all 299 fixed-work submissions
on both JIT and interpreter. The 819,200-byte System 6 boot disk has
4,608 bytes free and retains the full 1.5 MiB transposition table and
128 KiB reservation. Archived 3.2 remains the playing benchmark. D63 D
has not played a tournament or been timed on a physical Macintosh Plus.

Local boot image: `heracles/build/push/d63-D/mac.dsk`.
[Disk hashes](pilot/pulse/D.json) · [decision](pilot/pulse/result.json) ·
[why it works](#d63--did-the-clever-counter-win) ·
[reproduction](reproduce.md) · [card-by-card audit](pilot/adjudication.md) ·
[roadmap](../../reports/Superoptimizing%20Heracles%20for%20tournament%20play.md).

**Discovery method:** [what earned another trial](#how-to-run-the-next-discovery-round)
· [six workflows head to head](#d10--a-measured-six-cell-rehearsal)
· [costs and audit](#cost-ledger).

**Review checkpoint.** The time savings below are cumulative against
SprintAD at fixed work in Max Plus JIT. They measure how much less time the engine takes
to answer the same questions. Only clocked games test whether different
answers earned points.

| Development disk | Main change | Ordinary | Late | Second |
|---|---|---:|---:|---:|
| [D16](#d16--add-the-raw-word-decoder-to-d11) | Move and evaluation routines | 1.66% | 1.60% | 1.70% |
| [D28 Q](#d28--can-a-row-also-pay-for-its-inverse) | Share neural updates for opposite moves | 4.08% | 3.22% | 4.14% |
| [D32 J](#d32--do-the-parts-pay-together) | Optimize neural layout and instructions together | 6.16% | 4.00% | 6.11% |
| [D40 G](#d40--can-two-searches-share-one-stack-frame) | Share a search frame at the horizon | 7.21% | 5.95% | 7.14% |
| [D49 Y](#d49--what-did-the-one-bit-answer-save) | Answer the capture test directly | 11.03% | 9.27% | 10.96% |
| [D56 P](#d56--can-the-callers-stack-supply-the-table-entry) | Pack table writes on the caller's stack | 11.44% | 9.80% | 11.36% |
| [D63 D](#d63--did-the-clever-counter-win) | Schedule clock checks with a countdown | **12.00%** | **10.44%** | **11.92%** |

**Paused after D63.** The [D64 proposal](pilot/cadence.md) would check
the countdown on another emulator and on recorded game histories. No
D64 measurements have been taken.

**D51: no player promotion.** Y scored **29½/64 (46.09%) against 3.2**,
SprintAD 26/64 on the same starts. Paired increment +5.47 game
percentage points [−5.68, +16.62]. The faster disk delivered 11.88%
more work per debited tick on matched first turns. The 800-game
development screen is closed. [Timing, scores and uncertainty](#d51--did-y-turn-time-into-points).

**D53–54: what survived from earlier turns?** Stored moves and scores
both changed decisions. Replaying just the previous turn recovered six
of 64 complete move pairs. A compact snapshot recovered all 64 in
13.9% of the full search work. [Attribution](#d53--what-changed-the-first-different-move)
· [replay](#d54--which-part-of-the-table-mattered).
By the middlegame nearly every write faced two occupied slots, yet
[keeping displaced entries](#d58--what-did-the-full-table-throw-away)
covered less than 0.6% of the work even with free lookups.

**D59: test stops across two turns.** On 322 interruptions the unfinished
work left the submitted move unchanged. Removing it still changed the
[next move in 100 cases](#d59--did-the-unfinished-iteration-pay-next-turn).
The best [early-stop predictor on design](#d60--can-the-engine-spot-the-last-useful-finish)
found 61 useful stops in 81 attempts on transfer, but five immediate
move changes cost more than the work credited.
At an [independently fixed next-turn budget](#d61--which-search-chose-the-budget),
retaining the unfinished work's state gained 0.178 ply on average
across the upper half of budgets. Keeping the table mattered most.

**D43: G scored 62½/128 (48.83%) against archived 3.2.** SprintAD scored
59½ on the same openings. G delivered 7.84% more work per tick on
matched first turns. The paired increment was +2.34 game percentage
points [−5.01, +9.70]. **Stop this player screen.** Matching openings
and opponent again improved precision. [Games](#d43--did-g-win-more-points)
· [depth on identical positions](#d45--which-table-reader-cost-depth).

**D46–47: park the new history check.** Keeping only relevant predecessors
saved an estimated 5.26% and 5.95% of work to common depths on two new
blocks of 96 warmed middlegames. The ordinary timing workload saved only
0.07% and the second workload lost 15 total plies. [Mechanism](#d46--which-predecessors-matter)
· [replication](#d47--did-the-gain-survive-cold-and-late-starts).

**D29: earlier, separate screen.** On 64 fresh openings with colors
reversed, Q scored **50½/128 (39.45%) against archived 3.2**, SprintAD
57/128 (44.53%). Q gained 4.14% in work per tick on matched first turns
but lost 5.08 game percentage points relative to SprintAD [−11.77, +1.61].
[Paired comparison](#d29--does-the-exact-package-close-the-gap-to-32) ·
[independent timing](#d30--does-the-timing-result-travel).

**D33–34: keep the current search.** Skipping late quiet moves lost
too many verified cutoffs. Buying an intermediate search instead also
changed answers even when followed by the usual full retry.
[Skipping](#d33--what-did-the-reduced-scout-buy) ·
[retrying](#d34--can-an-intermediate-depth-filter-the-false-alarms).

**D36–37: 128 KiB available for search experiments.** Packing the neural
directory at boot let `d37-P` reserve that much contiguous memory with
the full transposition table (TT) and 300,872 observed heap bytes free.
[Row ordering](#d36--can-the-move-directory-give-memory-back) ·
[disk checks](#d37--can-a-real-disk-spare-128-kib).

**D35, D38: keep the paired test, park the extra table.** Checking
both signatures against the *same* predecessor was worth 0.114 pp
on the second block. The best net saving there was still only 0.270%
at the stipulated prices. [Refusals](#d35--which-history-actually-blocked-reuse) ·
[full bill](#d38--does-a-second-signature-survive-the-first-import).

**D39: keep the short timing test.** It found the fastest proof return
where choosing the smallest program missed it. The winning disk fell
21 ticks short of the ordinary gate. [Checks and choices](#d39--can-search-return-its-evidence-with-the-score).

**D41–42: park the repetition shortcut.** All 79,515 extra cutoffs
passed the draw checks. Taking them increased work to reach a common
depth, especially late. [Fixed-tree forecast](#d41--could-the-missing-cycle-even-be-played) ·
[what happened in search](#d42--what-happened-after-the-first-cutoff).

**D16 clocked result: 67/128 against SprintAD; no promotion.** That package
delivered 1.51% more work per debited second. Its game margin was +2.34
percentage points [−3.19, +7.88], so both harm and benefit remain
plausible. [Paired games](#d17--does-the-saved-time-change-play) ·
[full turn ledger](pilot/clock-match.json.gz). The benchmark remains
archived 3.2 (`S` in the trials), the
repaired default `Bsafe`, the optimization reference `SprintAD`. The
[earlier timed results](../../reports/Heracles%20architecture%20trials.md#cyclic-402-selection)
for SprintAD were 46.35% vs 3.2 and 56.51% vs Bsafe, 192 games each.
The target is a 7.8336 MHz MC68000, 4 MiB Mac Plus, bootable 819,200-byte
System 6 disk, cyclic 40 moves / 2 hours carrying surplus. The fresh
numbers below are development data. The sealed game panels have not
been used to select these changes.

**Learned evaluator decision: park both partitions.** The 68000 can reuse
a subtotal computed by a sibling. The cost was positional information.
Giving two authors measured prices changed proposal feasibility from
0/4 to 4/4, but none of the five designs tested after retraining passed
the complete recovery test. [D21–25](#d21--one-value-two-consumers) ·
[costs](#cost-ledger).

## How to run the next discovery round

**Use deterministic search for known choices. Ask for new ideas where
the choices themselves are missing.** This is a working rule for
development. The six workflows crossed two sources of proposals with
three ways of choosing. On [D10](#d10--a-measured-six-cell-rehearsal),
the heuristic, Gemini Decision 2 and Astra found the best generated
program in both orders. Jev missed it. All three model routers missed
the fastest author proposal. The operator already knew the key
opportunity. No general winner follows from one exposed task.

1. **Show what already exists.** The [D07 inventory](pilot/followups.md)
   cut proposals for already-implemented changes from four to zero.
   Derive the input domain from the producer: the “quiet” move list
   [also contained captures](pilot/domain.md).
2. **Ask what the caller can observe.** On [D48](#d48--what-can-the-caller-tell-apart)
   this question raised rediscovery from one of four ingredients to
   four of four. Test side ideas separately: Astra's deferred king
   check paid, while carrying an address across recursion [lost time](#d56--can-the-callers-stack-supply-the-table-entry).
   If the first answers coincide, [exclude the shared mechanism](pilot/diversity.md)
   in one retry and compare against another independent answer.
3. **Test the parts alone and together.** In [D32](#d32--do-the-parts-pay-together)
   the operand order alone saved 0.070% and the code alone 0.404%.
   Joint optimization saved **2.170%**. Use the same arithmetic and
   cost the whole caller. Nine short searches beat program size in
   [D39](#d39--can-search-return-its-evidence-with-the-score), but
   the [D15b](pilot/domain-check.json) short winner lost on longer work.
   In [D62–63](#d62--can-counting-do-its-own-scheduling) both authors
   agreed on one design. The simpler control beat it on the whole search.
4. **Change one thing after a miss.** Record the failure, predicted
   effect, parent, alternatives, budgets and rejection rule before
   scoring. Measured single-edit costs rescued [four invalid proposals](#d24--give-the-authors-measured-prices).
   Paired examples [hurt both authors](#d60--can-the-engine-spot-the-last-useful-finish).
   Keep the failures and test the next claim on fresh problems.
5. **Use the right endpoint.** Reproduce the whole played history for
   a changed tree. Set diagnostic count budgets independently of either
   engine and check the next turn. Use clocked games to select a player.
   A prospective workflow comparison still needs [two independently
   reserved families and comparable costs](../../reports/Superoptimizing%20Heracles%20for%20tournament%20play.md#freeze-one-challenger-for-two-unseen-families).

## D01–02 · Where to spend the next call

The four [masked controls](pilot/controls/) are real builds, not just
excerpts. A/B reproduced the FE exports byte-for-byte; both passed 11
host perfts. All four matched nine short guest submissions. First A build
failed reading the shared system disk during simultaneous private Podman
labeling; independent base copies fixed concurrent A/B. See [lock and
build incident](pilot/protocol.md). A/B/E/F spare bytes: 15,360 / 8,704 /
9,216 / 16,384. Different historical TT and evaluation contracts apply.

**Choosing a region and inventing a change are different problems.**
All four [free](pilot/free/) first choices proposed already-present work.
Given the region, [16 assigned calls](pilot/assigned/) produced a new
opposed-row representation and one search-only three-valued make/check
interface. Two otherwise well-rated scorer designs overflow on real
coefficients. One downgraded make design actually wins. Preserve
unconventional parents, run cheap numerical tests and sample rejects;
don't use model review as a veto. The context comparison didn't establish
an independent advantage for nonlocal excerpts. B already contains A's
answer; requests were stateless, and neither snapshot is a transfer test.

**Fixed information:** four [curated slates](slates.py) × two permutations;
a probe reveals one desk fact. “Witness” means historical opportunity;
open options may be better. H and uniform get perfect rejection of a
contradiction after paying. Different denominators for analytic controls.

| Router | Witness in probes | Witness nominated | Open / pass | Contradicted nomination | Nominee flips |
|---|---:|---:|---:|---:|---:|
| H, hand priority | 1/4 | 1/4 | 2 / 1 | 0 | — |
| Uniform, all ordered pairs | 24/48 | 20/48 | 20 / 8 | 0 | — |
| Jev 1.13 Free | 4/8 | 4/8 | 4 / 0 | 0 | 0/4 |
| Gemini Decision 2 | 6/8 | 4/8 | 3 / 1 | 0 | 1/4 |
| GPT-6.3 Astra | 7/8 | 7/8 | 1 / 0 | 0 | 1/4 |

[Routes](pilot/routes/) · [Gemini extension](pilot/extension.md) ·
[raw Gemini](pilot/gemini/). Median per-call seconds Jev/Gemini/Astra:
0.475/0.702/6.627. Jev bought a contradicted plan in all eight runs.
Nobody chose a contradicted plan at the end. These are four tasks, not
eight independent inventions, and this is recognition, not measured regret.

**D02 intervention: revert.** Only the second-probe question changed
after a shared first choice. On C (per-view accumulator invalidation)
Jev went from two contradictions and STOP in each order to one and the
witness. On D (book packing) both orders already bought the witness and
the open three-byte gap plan. Gemini nominated both witnesses in both
orders before and after; it added an unnecessary C probe. Neither beat
the parent on **both** cases. Keep the original question, as used in
D10. The calculations behind D: 312 distinct moves, 1,897 flagged moves,
8,837,604 largest gap, 12,112 bytes for Rice hashes and 23,574 payload
bytes with move dictionary before decoder. [Lock](pilot/repair.md) ·
[Jev](pilot/repair/) · [Gemini](pilot/repair-gemini/) · [desk checks](repair.py).

## D03, D07, D09 · Two exact changes from different sources

The [first calibration](pilot/engineering.md) rotates the NNUE branch
without changing length. Predicted 2,293 ordinary ticks; saved 2,320.
The rebuilt reference and an unreachable-word relink reproduced the
archived JIT timings. The linked old/new loop test covered 268,402,689
logical lane pairs. This validates pricing here, not on physical silicon.

**D07 intervention: retain for larger trials.** [Appending factual
implementation inventories](pilot/followups.md) reduced stale first
choices from 2/2 to 0/2 on each of classical E and neural F. Desk passes
rose from zero to two each. [Rulings, second choices, costs and bias](pilot/adjudication.md#d07--free-choices-with-implementation-facts).
Three of four proposals then hit the same loop. Check the exposure:

| Ordinary workload | Suffix comparisons | Eligible for Sol's block scheme, optimistic |
|---|---:|---:|
| E | 97,017,635 | 257,087 |
| F | 95,505,430 | 280,296 |
| SprintAD | 41,499,756 | 45,350 |

[Census](pilot/scans.json) includes the first activation, which itself
requires a rebuild. Park that scheme. [Astra's F card](pilot/visibility/F-inventory-L.json)
instead used `CMP; DBLT; BGE; …; DBRA`. DBLT loops without a separate
branch on non-improvements, exits **without decrementing** on a strict
improvement; DBRA supplies that decrement. Preserve first ties and final
updates. Checked 33,920 cases and the three linked sites. On F, stock /
scalar DBRA / DBLT: 761,792 / 751,097 / 745,728 ticks, 2.109% vs stock,
0.715% vs the matched scalar. The [census gate](pilot/picker.md) then
allowed [transfer](pilot/transfer.md) to the existing SprintAD assembly
picker (retain its actual winner pointer). Prediction 0.257–0.312%;
observed 0.272%. Increment on top of rotation 1,933 vs 1,932 alone.

## D05–06, D08 · Follow a surprising proposal and audit the losers

[Sol's proposal](pilot/assigned/A-uses-S1.json) places two word rows
on opposite sides of one zero. For logical accumulators L,H store
`−2L + 65536·2H` modulo 2³². Clamp at 128; access offsets `−2q,+2q`
about center 256, stride 514. Repair the borrowed high word by **one**
when the original signed low is negative. I supplied a streaming
canonical Huffman word format/decoder, register allocation and schedule.
The [enumerated rival](fidelity.py) keeps both rows forward, uses
`4L + 65536·4H`, offsets `4q,4q+2`, stride 516. Both fold +8 into bias.
Neither clips to the historical input codebook. Active weights −254…185,
358 symbols, 30,065 stream bytes, 32,445 compressed network bytes.
Conservative doubled/quadrupled lane bounds 18,422/25,540, score bound 22,801.

| On A's search | Float RMSE, cp | Ordinary ticks | Installed bytes free |
|---|---:|---:|---:|
| P original | 11.2456 | 720,336 | 15,360 |
| I historical QA128 scorer only | 5.8192 | 722,086 | 10,752 |
| G interleaved | 5.2985 | 716,553 | 10,752 |
| X opposed | 5.2985 | 715,379 | 10,240 |
| R rotated G | 5.2985 | 714,087 | 10,752 |
| T / U interleaved split tails | 5.2985 | 715,312 / 714,072 | 10,240 |
| Y opposed reversed tails | 5.2985 | 714,048 | 10,240 |
| A9 sampled adjacent rows | 5.2985 | 718,626 | 2,048 |

[Lock](pilot/layouts.md) · [fidelity](pilot/fidelity.json) ·
[schedule follow-up](pilot/followups.md). Equal weighting on 1,024 public
positions, before routing, not the game's score. Rounding alone 11.2557;
endpoint and rounding 10.9839. P→X changes all 56 full search traces and
16 final moves. Only the **same-arithmetic** group isolates speed.
All have 1,024 host/guest evaluation comparisons, nine short and 56
ordinary submissions, 2 MiB TT. Additional G/R/T/U/X/Y checks: 2,277,100
refresh comparisons each (1,037 roots, 52,007 rejects, EP, castles,
promotions, crossings, cache hits, siblings and undo). Linked pairs:
268,402,689 interleaved, 339,406,929 opposed. Observed heap free ≥951,566,
stack slack ≥42,746. See `pilot/*-check.json`.

**Correct the attribution.** X initially saved 1,174 ticks vs G, but
R beat X by 1,292. Matched T→X **lost** 67 and U→Y saved only 24
(0.0034%). The alternative is real; the apparent speed win was schedule.
Don't credit the winner of a post-hoc schedule search as independent.

**D08 [random audit](pilot/ports.md).** The deliberate X port did not
count. [Draw before builds](pilot/draw.json): A9 and BP. A9 is slower
than G on all 56 (0.2893%) and fits the historical disk, below today's
eight-block spare rule. Historical B / BH (whole fusion) / BP (sampled
paired hash delta) 731,418 / 717,192 / 729,508. Savings 1.9450% and
0.2611%, respectively, on every ordinary root. Full historical host traces
and guest submissions on 9 short + 17 special + 56 ordinary, guest perft
and resource checks; all four ports including controls built first try.
[Rejoin audit](pilot/adjudication.md#d08--rejoin-and-rejection-audit).
One rescued design is enough to reject a hard model veto, not estimate recall.

## D10 · A measured six-cell rehearsal

One assigned make transaction. [Lock](pilot/transaction.md) · [field](pilot/field.md)
· [equations and rejected assignments](pilot/equations.json) ·
[sealed choices](pilot/choices/seal.json). F = generative writers; G =
operator-specified grammar. Cross each with H (nominal fast-path clocks),
D (Jev, and Gemini as replication) and L (Astra). Same two probes,
anonymous IDs and two orderings. Nominations before long results. A
shared measurement is replayed information, not independent equal-cost work.

**G is answer-aware.** The roadmap supplied the side opportunity, the
operator supplied the sign/address equation. Four parity assignments
toggle side exactly once for real moves; preserving the helper roles
leaves only main departure. `s+8` is always an unused 0x88 square, +64
the only legal fixed byte displacement into these holes. Store both key
widths XOR side there. Only main origin consumes it; null, victim, rook
and promoted arrival use ordinary keys. Helpers compose by XOR. Separately,
the list bases relative to board+256 are 0/16/34/42. Subtract 32 from
each in destination padding. Adding the slot yields the list index with
displacement 32 **and** dispatch sign: even the last black nonpawn is
negative; the first white pawn is positive. Only biases 32/33/34 work.
Move clock clearing into pawn and promotion paths. The joint change wins,
but the two parts are independently useful; don't mistake additivity for
an emergent interaction.

**All four F authors** independently proposed the +64 fold. Three bought
unnecessary insurance for D2; actual assembly preserves it. Keep their
costs. S1 duplicates a 16,448-byte table; L0/L1 place the same protection
on different sides of argument setup. Both are charged. First builds,
original host binary, independently reconstructed all boot keys, spare
words and row pointers, 1.5 MiB TT, full handoff and 203 submissions each.

| Slot | Change | Short ticks | Ordinary | Late | Boot to TT |
|---|---|---:|---:|---:|---:|
| Ref | SprintAD | 17,037 | 711,148 | 957,173 | 1,411 |
| G0 | Local immediate keys and list arithmetic | 16,987 | 709,160 | 953,726 | 1,411 |
| G1 | Fold only | 16,995 | 709,460 | 954,212 | 1,413 |
| G2 | Signed slot only | 16,979 | 708,909 | 953,267 | 1,412 |
| G3 | Fold + signed slot | 16,936 | 707,206 | 950,305 | 1,413 |
| S0 | Stack save | 17,009 | 709,937 | 955,277 | 1,412 |
| L0 | Register, inner | 16,999 | 709,609 | 954,571 | 1,412 |
| S1 | Private table | 16,996 | 709,466 | 954,213 | 1,414 |
| L1 | Register, outer | 16,999 | 709,608 | 954,571 | 1,412 |

No strict within-field rank reversal; L0/L1 short tie separates by
one ordinary tick. G3 beats best single G2 by 1,703 and local G0 by
1,954 ordinary ticks. F's fastest, S1, saves 0.2365% vs stock, below
the pilot 0.25% floor. All eight faster on 56/56 ordinary, none slower
late. G3/S1 leave 9,728 installed bytes, others 10,240. Boot ticks to
TT publication are distinct from search and not total user-visible boot.
[Interpreter state differentials](pilot/states.json) vs [control](pilot/states-ref.json):
each 3,847 attempts in 178 configurations, 382 rejects, 127 checking
returns, 10 pinned EP history cases, both entries, accumulators on/off,
special moves and clock/history edges. Compare canonical live fields,
Undo, selected history slots and rollback with C, after relocation-normalized
kernel comparison. Not every byte of inactive state.

| Selector | G nominations | G ordinary / late regret | F nominations | F ordinary / late regret |
|---|---|---:|---|---:|
| H | G3, G3 | 0 / 0 | L0, S1 | 71.5 / 179 |
| Uniform pairs | all 12 ordered | 893.33 / 1,557.5 | all 12 ordered | 71.25 / 179 |
| Jev | G0, G0 | 1,954 / 3,421 | L1, L1 | 142 / 358 |
| Gemini Decision 2 | G3, G3 | 0 / 0 | L1, L1 | 142 / 358 |
| Astra | G3, G3 | 0 / 0 | L1, L0 | 142.5 / 358 |

Regret = ticks lost to the best in **that field**, averaged across
orders. Gemini stopped after one G probe once. All three model routers
bought both near-duplicate registers in F and missed S1. The upstream
failure, one mechanism in four slots, motivated D14. Neither more
reasoning nor the cheaper router earned a general preference here.

## D11 · What fits together on one real disk image?

[Lock](pilot/package.md) · [JIT and full checks](pilot/package-jit.json)
· [interpreter](pilot/package-interp.json) · [second workload](pilot/package-transfer.json).
`ordinary` = 32 cold + eight warm triples; `late` = 32 histories × three
turns, 102,400-count cap. 51 special submissions at three interruption
limits count toward parity, not primary speed. Positive numbers below
are ticks saved vs the same reference JIT. Interpreter totals check for
dependence on execution core; they are not a paired hardware estimate.

| Build | Ordinary saved | Late saved | Interpreter total ordinary / late |
|---|---:|---:|---:|
| D03 rotation | 2,320 | 1,968 | 708,829 / 955,204 |
| D09 picker | 1,932 | 1,306 | 709,216 / 955,868 |
| D09 both | 4,253 | 3,278 | 706,895 / 953,895 |
| D10 G3 | 3,942 | 6,868 | 707,223 / 950,308 |
| D10 S1 | 1,682 | 2,960 | 709,466 / 954,213 |
| D11 both + G3 | **8,188** | **10,145** | **702,974 / 947,030** |

Prediction 8,195/10,146; observed within 7/1 ticks. D11 JIT 702,960 /
947,028: 56 faster ordinary, 94 faster and two tied late. Additional
96 cold public fixtures, 65,536 counts, same host traces: reference
757,513, both 752,602, G3 753,183, package 748,284 (−1.2183%, 95 faster,
one tie). This workload was previously seen for evaluation. All disk
gates passed: 9,728 installed bytes free, TT 1,572,864, minimum observed
heap free 951,736, stack slack 42,144. Start to TT 1,413. Rechecked
linked scorer, picker, move kernel and table identities. Local artifact:
`heracles/build/push/d11-all/mac.dsk`; application SHA-256
`a4650c781faf0c6df7913f768fba2295f78037aaec095df69a9aae71829ba93f`.

## D04, D12 · Can more table evidence buy more search?

**D04: park.** A [shadow alternative](pilot/census.json) survives only
to the next write to that slot. Count only extra direct cutoffs, merging
their following work intervals per decision. No shadow result influences
search. 16,841 ordinary / 148,241 late extra cutoffs, but replacing the
winner blindly loses 61,473 / 309,163. Raw counts 116,652 / 574,884
shrink to 82,508 of 5,734,400 (1.4388%) / 401,221 of 8,799,516 (4.5596%).
Even/odd whole-family blocks 1.4838/1.3938 and 4.7424/4.3606%, both
below 2/5%. Static-only opportunities and other-key evictions excluded.
History refusals without a usable rival (AB+q: 56,814+20,423 ordinary,
459,937+243,534 late) suggest testing an alternative proof, separately.

**D12: refine, then park.** Grant every denied regular non-PV AB cutoff
from the same real turn and ply with complete history and two real,
reversible paths from the root. Track the actual score writer, even
after a move-only write. This initially clears the late bar. Then retain
the actual reversible proof edges (including checked q evasions),
graft verifiable imports and reconstruct moves and boolean repetition
answers. Disallow unresolved imports, passes and clock terminals.
Replaying the source and target checks board state as well as keys.
No result is used for play. [Scope](pilot/refusals.md) · [first screen](pilot/refusals.json)
· [refinement](pilot/evidence.md) · [events and examples](pilot/evidence.json).

| Union of covered following counts | Ordinary | Late |
|---|---:|---:|
| Free grant in scope | 0.3852% | 7.4261% |
| Reconstructed, all answers preserved | 0.2663% | 2.2340% |
| Of these, identical-prefix only | 0.1278% | 0.9188% |
| No mutable-prefix intersection or unresolved positive | 0.2569% | 2.1103% |
| Project to low six bits | 0.1424% | 1.1892% |
| Plus direct 16,384-slot residency | 0.1404% | 1.1603% |

Both observers match all 152 baseline traces; the second reproduces
the complete first event stream by digest. Of 100,406 eligible late
refusals, 54,096 were opaque. Among the rest, 315,720 queries exhibited
1,402 inserted and 2,870 lost answers. Ordinary: zero inserted and six
lost. Don't infer safety from equal scores or from a clean 4,096-bin audit.
Late free grant by block 6.1267/8.8398%; reconstruction 1.7610/2.7485%;
compact 0.9241/1.4172%. Five reconstructed late intervals were censored;
all recorded work up to interruption was granted. At mean recorded price,
reconstruction permits only ~41 ordinary, ~307 late gross clocks per
remaining count, compact ~22/~158, before paying for millions of merges,
writes and failed probes. A 64-bit signature alone costs 128 KiB for
16,384 slots. These are optimistic recorded-work screens for this scope,
not dynamic speed estimates or proofs about all possible certificates.

## D13 · Does a repeatedly reduced quiet merit one full scout?

**Park the ticket and its selector.** [Locked design](pilot/ticket.md)
· [400 public histories](pilot/cohort.json) · [forks](pilot/ticket.json)
· [symmetric labels and signed differences](pilot/price/result.json).
One decision per new eight-ply family, 251 six-ply clusters, 200 warm.
Observe complete iterations, merge retries by move; at the first eligible
completed depth ≥6, select the longest run of reduced-only fail-lows.
Next depth, remove just one actual reduction. Pay the whole continuation
through submission under the same 102,400 count cap. Independent stock
probe, identical traces up to each action and on every no-fire. All 368
nominations occurred at depth **six**; the “last reduction ≥2” bit was
almost constant. Control draws use a different eligible move when available.

| Schedule vs stock | Fired | Changed | d15 mean pp [cluster 95%] | ≥10 repairs / harms | Mean at ply 40–120 / outside |
|---|---:|---:|---:|---:|---:|
| One scout | 367 | 26 | +0.049 [−0.121, +0.273] | 2 / 0 | +0.138 / −0.055 |
| Random eligible scout | 366 | 20 | +0.099 [−0.004, +0.251] | 2 / 0 | +0.0005 / +0.214 |
| Order nominee second | 330 | 41 | +0.076 [−0.250, +0.431] | 4 / 2 | −0.156 / +0.349 |

216 inside, 184 outside. Fires cost 20,914 / 23,553 / 28,933 total
subtree counts, no interrupted intervention; these are not incremental
costs. All turns, including unchanged, contribute. Opponent WDL after
stock minus after candidate, times 100. Hindsight per-row ceiling **0.1405**
falls short of 0.25. Optimal actions in the 16 observable cells give
0.0560, only **0.006875** over constant vs 0.10 required. Removing the
largest absolute cluster changes +0.049 to −0.032. One row (214) supplies
57% of positive mass. Rechecking *every* ticket change flips the d15
sum +19.65 to −1.10 at d19 (four strict sign conflicts); Demolito d14
logistic sum +16.29 (five). The second-order control also loses its
positive mean without its largest cluster. Don't fit the table or infer
a game gain. The failure was **low and unstable value per intervention**,
not lack of eligible moves. Next skill experiments need to distinguish
evidence that matters from frequent, inexpensive retries.

## D14–15 · A winning idea on a faulty assignment

**D14b: keep the second-author exclusion for further study.** After a
shared first proposal, ask for another independent answer or supply the
first and exclude its mechanism. On the assigned problem descriptions
the sum of distinct feasible designs per pair rose **3→4 on each of two
kernels**, with all slots usable. Pool across authors instead and attack
query diversity was flat. Three transport errors, three replacements
with matching request digests, one carried successful anchor, eight forks.
[Predictions](pilot/diversity.md) · [bounded recovery](pilot/transport.md)
· [actual rulings](pilot/adjudication.md#d14-and-d14b--excluding-the-first-mechanism).
These grades were exposed to provenance and later failures.

**D15: reject three implementations, correct the assignment.** My quiet
move packet excluded promotions and captures. But
[`movegen_quiet`](../engine/movegen.c#L417-L471) emits underpromotions,
including captures, and the [partition caller](../engine/search.c#L870-L887)
can pass them through. Only one of six unassisted Q cards survived this
check. Every short search and 1,004 interpreter lists per path, including
the entire *assumed* key domain, passed. Longer searches then returned
the right move with a **wrong score**: H at ordinary 2 (57 vs 62), W
and J at late 10 (67 vs 62). All three are excluded. See [original
contract](pilot/partition.md), [failure record and new lock](pilot/domain.md).
Derive future inventories from the producer and build at least one
independent check without relying on the packet.

**D15b: select W2.** [Sol's anchor](pilot/distinct/anchors/QS.json) used
one raw word lookup instead of extracting two squares and assembling a
history offset. At boot, store the byte offset `2*(64*from64+to64)` at
word index `(m & 32767) ^ 16384`. The hot loop doubles the original
move modulo 65536 and uses a signed displacement about the midpoint.
Capture bit 15 vanishes. I added the missing bit-7 aliases at both
promotion ranks. The [enumerator](domain.py) covers 24,576 raw words
mapping to 20,480 entries within 65,280 allocated bytes. Preserve the
original move for swaps, and the masked decoder if allocation fails.

| Valid implementation | Short | Ordinary | Late | Boot to TT |
|---|---:|---:|---:|---:|
| C counted loop | 17,019 | 710,802 | 956,663 | 1,411 |
| H2 counted + two byte tables | 17,019 | 710,802 | 956,663 | 1,411 |
| W2 raw word | 16,967 | **707,500** | **951,941** | 1,429 |
| J2 counted + raw word | **16,957** | 707,552 | 952,005 | 1,429 |

J2 won short but lost both long comparisons to W2. C/H2 tie even
per root on both long workloads. W2 saved 3,302 ordinary ticks over
H2 and 0.5130% ordinary / 0.5466% late over stock. All repaired ports
passed the full handoff, 203 JIT submissions and [1,068 lists per
path](pilot/domain-check.json) with both end ranks, capture states,
lengths 0–218, ties, signed extremes and guard words. Forced-null paths
for W2/J2. W2 interpreter: 707,518 / 951,941, same 203 submissions.
This was an assisted repair of the anchor, not a win for exclusion.

## D16 · Add the raw-word decoder to D11

[Lock](pilot/combined.md) · [gate](pilot/combined-result.json) ·
[JIT](pilot/combined-jit.json) · [interpreter](pilot/combined-interp.json).

| Workload | Ticks | Saved vs SprintAD | Faster / tied / slower | Increment vs D11 |
|---|---:|---:|---:|---:|
| Ordinary | 699,318 | 11,830 (1.6635%) | 56 / 0 / 0 | 0.5181% |
| Late | 941,820 | 15,353 (1.6040%) | 94 / 2 / 0 | 0.5499% |
| Second workload | 744,615 | 12,898 (1.7027%) | 95 / 1 / 0 | 0.4903% |

Within 6 / 24 ticks of additive predictions. Interpreter totals 699,316 /
941,820. Same linked kernels, host binary, network and book. Read every
reachable raw offset back from the clean disk after boot. Rechecked
[moves and rollback](pilot/combined-states.json) and [partition including
fallback](pilot/combined-domain.json). 9,216 installed bytes free, TT
1,572,864, observed heap free ≥886,044, stack slack 42,144, TT published
at 1,430 ticks. Local boot image `heracles/build/push/d16-all/mac.dsk`.
Application `a13aa75849b86343eb719eb22baf99590c63992e5caca6045acb1852f7bd2331`;
tested disk `7cd3d3cdd720b12a3a1d496c65e38db900d8f5f193edddb2f57ad128abc6720c`.

## D17 · Does the saved time change play?

**Yes for work delivered, unresolved for score.** [Protocol](pilot/clock.md)
· [starts](pilot/clock-panel.json) · [A/A](pilot/clock-control.json)
· [match](pilot/clock-match.json). At the locked single look:

| D16 vs SprintAD | W | D | L | Points |
|---|---:|---:|---:|---:|
| White | 25 | 28 | 11 | 39/64 |
| Black | 11 | 34 | 19 | 28/64 |
| Both | 36 | 62 | 30 | 67/128 |

Opening pairs from 0 to 2 points: `[3,8,38,10,5]`. Margin +2.34375 pp,
SE 2.768, paired t 95% [−3.188,+7.876], six-ply cluster bootstrap
[−3.125,+7.812]. Both 400-ply caps as losses: +1.5625 pp. No illegal
move or flag. 66 checkmates, 46 threefolds, seven insufficient material,
six fifty-move, one stalemate. Neither equivalence nor superiority follows.
Do not extend this match or add the estimate to an earlier result vs 3.2.

16 control pairs had identical results by color, moves, search stops,
clocks and turn logs. Every turn across 32 control and 128 match games
was re-refereed; **4,610 + 19,655** host replays at observed stops, zero
disagreements. Ten prefix plies free but counted. At the identical first
White decision in each leg (35 moves left, 11,672/23,344 soft/hard),
D16 used 4,905,998 counts / 614,609 debited ticks vs 4,839,958 / 616,484.
Four count increases, three deeper completions, no different move. All
64 pairs eventually diverged: absolute ply 14–53, median 24.5. See
`first_different_ply` in the match file, in panel order after the controls.

Across the resulting **different positions**: D16/SprintAD 538.52/530.50
counts per nominal second, 12.510/12.447 mean completed depth, 798/800
hard stops, worst overshoot 12/13 ticks, maximum delivery five each.
Guest dispatch to mailbox idle charged once; flag checked before cyclic
credit of 432,000 ticks. Both colors, including subsequent periods:

| Move within cycle | Turns | Hard stops | Maximum over hard | Minimum remaining before credit |
|---|---:|---:|---:|---:|
| 38 | 422 | 31 | 9 | 7,952 |
| 39 | 414 | 42 | 8 | 6,089 |
| 40 | 408 | 48 | 10 | 2,585 |
| 41 (next 1) | 398 | 28 | 7 | 413,896 |

## D18 · Can we trust child grading to select a player?

**No selection authority.** [Before](pilot/calibration.md) · [results](pilot/calibration/result.json).
On 256 new TWIC 1611 histories with distinct six-ply clusters, identical
Bsafe at 128,000 vs 81,920 counts changed 34 submissions. Both halves
favored the larger budget (+0.121/+1.087 pp). The primary d15 estimate
was +0.604 pp per root [−0.033,+1.608], missing the positive lower
bound. Two ≥10 pp repairs and one harm. Drop the largest absolute case:
+0.220. Whole-disagreement audit, d19 +0.507 [−0.297,+1.564], Demolito
d14 +0.095 [−0.124,+0.382], two/nine strict sign conflicts with d15.
The historical game slope and these diagnostic points have different units.
Even this large advantage is hard to resolve; use games for close choices.

## D19 · Restrict near-duplicate probes or combine the designs?

[Lock](pilot/attacks.md) · [menu](pilot/attack-menu.json) · [nominations](pilot/attacks/seal.json)
· [measurements](pilot/attacks/result.json). T/U mark long rays or
immediate hits in a private mask and test the actual piece in a register
or memory. R keeps both orientations of the step lookup accessible with
one base. B counts zero masks with DBNE; rejections need the omitted
decrement. K tests knight/king with `&0x44`. T/U/R are assisted Astra
ports, K a Sol sub-edit. B and the crosses came from the operator.

| Attack query | Short ticks | Ordinary saved | Late saved |
|---|---:|---:|---:|
| T / U | 17,017 / 17,018 | 720 / 721 | 1,340 / 1,341 |
| R | 17,034 | 116 | 139 |
| K | 17,034 | 137 | 262 |
| B | 17,024 | 450 | −415 |
| TR | 17,014 | 784 | **1,425** |
| TB | 17,005 | 1,170 | 926 |
| RB | 17,020 | 566 | −284 |
| M = TRB | **17,004** | **1,228** | 1,007 |

All nine: 203 JIT submissions, clean tables, full handoff and resources,
10,240 installed bytes free. [Interpreter geometry and register
checks](pilot/attacks/states.json): 171,102 per kernel including control.
The diagnostic first failed to compile because the engine defines names
only on ranks 1/8. Added local coordinates for a6/c2 before running it.
T/U short ordering reverses by a single tick. B's effect changes sign
late. M beats every subset on ordinary but saves only 0.173%, below the
0.25% gate. **Park all nine** before full interpreter scoring.

| Two probes, regret in ticks vs best of T/U/R/M | Ordinary, parent → restrict | Late, parent → restrict |
|---|---:|---:|
| Uniform | 253.83 → 211.46 | 167.33 → 195.04 |
| H | 508 → 0 | 1 → 334 |
| Jev | 508 → 508 | 1 → 1 |
| Gemini Decision 2 | 0 → 0 | 334 → 334 |
| Astra | 0 → 0 | 334 → 334 |

Same nominations in both permutations. Removing the other tag option
after a tag purchase helped H's primary score but hurt it late. Jev chose
T then R and kept T; Gemini chose T then M and kept M; Astra chose M
first then T and kept M. No model spent both probes on tags even without
restriction. **Do not adopt the restriction** on this evidence. D10's
failure was real but did not recur. A mixed proposal can win this menu
without being worth implementing in the player.

## D20 · Let the first evaluated child pay for its siblings

[Design](pilot/owner.md) · [observer failure and bounded recovery](pilot/standalone.md)
· [per-root ledger](pilot/owner.json). Try a 16-lane tail per view which
sees pawn/king squares, counts of knights, rooks and queens, and bishops
by square color. On a quiet N/B/R/Q move neither view, mirror nor phase
changes for this tail. If the two roles are negatives after rounding,
one unshifted White-frame value serves either side. F only passes known
values down. **A** lets the first evaluated descendant publish to the
nearest live ancestor at the start of the invariant run, even if that
ancestor never needed an evaluation. **D** keeps two side-specific
values at the same owner, avoiding the opposite-role restriction.

| Reused full readouts | F | A | D | Modeled net saving F / A / D |
|---|---:|---:|---:|---:|
| Ordinary | 22.82% | 40.75% | 35.90% | 0.913 / 1.440 / 1.272% |
| Late | 18.34% | 32.87% | 26.49% | 0.434 / 0.700 / 0.563% |
| Second workload | 21.57% | 40.24% | 35.74% | 0.863 / 1.419 / 1.265% |

The original observer assumed a live stack. A forced-move readout precedes
stack activation at late index 79; count it as a standalone miss. In
the corrected run all 248 host traces agreed. Rebuilt a full descriptor
from squares after **every** push and at every readout. Ordinary: 431,307
additional hits over F, 2,388,734 prospective copied perspective steps.
Blindly trusting a reused slot without clearing would see 1,651,382
incompatible descriptors. 479,191 A hits saw the opposite turn from the
writer. The owner walk reached 11 edges ordinary and 14 late.

**A and D earn prototyping, F misses.** Against the D16 clock denominator,
using the mean of three observed 16-lane block prices, 224 clocks per
copy, charging 16 per push and 40 per walked edge, A can spend a further
668/545/664 clocks per readout before breaking even. The table assumes
150. These are traffic estimates on **unchanged** SprintAD, not measured
Mac savings or scores for a refit. The smaller gap A vs D suggests testing
whether the restriction on the learned readout is worth its cost.

## D21 · One value, two consumers

[Lock](pilot/compile-tail.md) · [fixture](pilot/tail/projection.json) ·
[oracle](pilot/tail/oracle.json) · [decision](pilot/tail/result.json) ·
[interpreter](pilot/tail/CA-interp.json). **Keep CA as an execution
mechanism.** An unchanged input row lets a move copy 16 accumulator
words per view (C). The same fact plus opposing readout weights lets an
evaluation share the pre-shift subtotal with an ancestor (A). One word
at offset 206 in the 208-byte slot records unknown (−32768), link to
predecessor (−32767), or a value. Initialize on every push. Publish into
the owner, never a link. This makes even a sibling's first miss useful.

| JIT ticks | Dense | C | A | CA | CA saved | Over faster single, pp of dense | Extra ticks beyond additive |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ordinary | 714,552 | 712,676 | 709,315 | 706,026 | 1.1932% | 0.4603 | 1,413 |
| Late | 947,863 | 946,969 | 948,162 | 945,276 | 0.2729% | 0.1786 | 1,992 |
| Second | 764,738 | 762,768 | 759,630 | 756,123 | 1.1265% | 0.4586 | 1,537 |

The four first builds run the **same changed network**. Its last 16
lanes per view use class averages, opposite roles and one extra halving
(worst span 37,849 → 18,923; accumulator bound 6,354; 29,622 compressed
bytes). No adding these gains to D16. Each passed 11 host and three guest
perfts, 98,304 LUT entries, 1,024 numerical and guest checks, full TT
and all 299 JIT submissions. CA matched all 299 on the interpreter
(706,028 / 945,277 / 756,123). 8,704 installed bytes free, observed
heap free ≥885,184, stack slack 42,704, TT publication 1,427 ticks.

## D22 · Check the state, including when nobody reads it

[Lock](pilot/tail-audit.md) · [state audit](pilot/tail/states.json).
Reconstructed coefficients and booted bytes independently and compared
linked kernels modulo identified relocations. The Mac produced moves;
python-chess checked legality. Rebuilt the unclipped live views from the
board and classified links by canonical feature multisets. Passed 2,728
demands on 36 roots, 1,033 real pushes, one null, 1,034 undos, 46 rejects,
11,275 clean views and 7,819 live words. Included a 14-link publication,
opposite turns, both mirror backfills, dirty hits, promotions, EP,
castles, 28 standalone demands and two phase 7→6 transitions.

Detected **908/908 deliberate corruptions**. Score comparisons missed
595/626 single-unit errors and all 282 contaminated unknown words on
dirty hits. No natural discrepancy. One economic correction: phase ≤6
can copy lanes but uses the C endgame route and cannot use the subtotal.
D20 credited too many reads. Price the actual route from here on.

## D23 · Which lanes can forget squares?

[Lock](pilot/capacity.md) · [extraction](pilot/capacity/data.json) ·
[assignment](pilot/capacity/fit.json) · [scores](pilot/capacity/result.json).
**Keep signed-residual assignment for study; park this 32+16 partition.**
The only unsafe span before D21's halving was in bucket zero, outside the
memo path. Tie roles only in buckets 3–7. On 8,192 actual training boards
greedily choose the next feasible lane minimizing the *sum's* squared
change, so errors can cancel. Initial pre-shift SSE fell from 6.21 billion
in file order to 1.17 billion. Fit all inputs and heads with quantized
forward evaluation. Paired shuffles, identical 20 epochs, no checkpoint
selection. 262,144 training and 32,768 drift examples from 5,570,969
legacy boards. Checked archived feature addresses, scores and labels;
discarded 1,943 duplicates. The parent has seen this corpus.

| Fit | Visit RMSE vs SprintAD, cp (1 / 2) | Ordinary flips % | Late flips % |
|---|---:|---:|---:|
| D dense 48 | 15.90 / 15.60 | 3.12 / 3.02 | 2.87 / 2.71 |
| H dense 32 | 42.86 / 42.99 | 5.72 / 5.65 | 11.82 / 11.66 |
| W row ties | 23.72 / 23.65 | 4.11 / 4.29 | 5.07 / 4.70 |
| O role ties | 17.21 / 17.05 | 3.32 / 2.96 | 3.61 / 3.82 |
| J joint, greedy | 23.93 / 24.18 | 4.07 / 4.14 | 5.97 / 5.74 |
| F joint, file order | 34.93 / 35.06 | 6.41 / 6.34 | 6.13 / 5.71 |
| U joint, uniform feasible | 34.73 / 34.97 | 6.71 / 6.37 | 6.48 / 6.53 |

All 14 exports passed numerical checks. On 19,261 archived visits, J beat
F and U by about 31% RMSE with fewer ordinary flips; the initial J/U/F
ranking survived in both fits. W cost much more than O. J vs D passed
visit RMSE (+8.03/+8.58 cp), mapped MSE ×10⁴ (−0.874/−0.328) and ordinary
crossings (+0.946/+1.118 pp). **Late +3.107/+3.027 pp** exceeded the
2 pp limit. J1 opened 153 old cuts and cut 72 old opens vs D1's 60/48.
Only 35 late and 51 ordinary roots contributed 3,766 and 15,121 sampled
windows. Post hoc, 3,155 late samples were bucket 3 alone. These are
fixed `score >= beta` comparisons, not observed changes in search or play.

## D24 · Give the authors measured prices

[Lock](pilot/islands.md) · [traffic and single edits](pilot/islands/exposure.json)
· [raw calls](pilot/islands/writers/) · [all slots](pilot/islands/result.json).
Split selected pairs of reflected squares out of the large N/B/R/Q input
classes. A move crossing classes loses both a copy and a potential link.
Rechecked all D20b per-root traffic, exact search traces and the class
test on 25,984 directed transformed edges per partition. Replayed actual
push, synchronization and read order. With the corrected phase route
the parent prices at 1.405/0.466/1.352% ordinary/late/second; charging
48 clocks per eligible quiet for a class check gives 1.301/0.354/1.248%.

| Four slots each | Usable | Best reduction in initial balanced RMS | Uniform slot, including misses |
|---|---:|---:|---:|
| G rank single gains per broken link | 4 | **6.33%** | 3.79% |
| F authors with rules and totals | 0 | 0 | 0 |
| F+ add 128 measured single edits | 4 | 5.96% | 5.08% |
| M extend F+ to next G budget | 4 | 6.21% | 5.52% |

Sol and Astra each went from 0/2 to 2/2 usable. Both improved their best
credited result. **Keep the table for further study.** All F designs were
well formed but missed an execution price. M cost another four evaluations;
M3 repeated F+3 (15 unique sets). G3 here means a 29-cell exception set,
unrelated to D10's G3. It reduced phase-balanced initial RMS from 23.322
to 21.846 cp. It broke 165,319/1,876,702 ordinary links (8.81%) but
880,033/2,723,093 late (32.32%). Modeled saving 1.155/0.119/1.045%.
These are old-tree estimates. No actual Mac code or speed claim for
the exceptions. One constrained design task cannot establish who invents
new representations.

## D25 · Did the ranking survive training?

[Lock](pilot/recovery-fit.md) · [sealed recommendations](pilot/recovery-fit/seal.json)
· [192 new histories](pilot/recovery-fit/panel.json) · [stock traces](pilot/recovery-fit/windows.json)
· [scores, directions and gates](pilot/recovery-fit/result.json).
**Park square exceptions. Revert the added old-window probe.** Freeze the
five distinct qualifiers, then change only the row groups in the D23 fit.
On TWIC 1611, matched stock and observer at 65,536 counts, cold, entire
legal prefix. No overlap with 332,984 distinct canonical D23 inputs.
6,788 late windows from 73 roots, 17,556 ordinary from 96. Repeated
visits within searches retained; roots are the sampling units.

| Slot | Old late flips %, 1 / 2 | Fresh late %, 1 / 2 | Fresh ordinary %, 1 / 2 |
|---|---:|---:|---:|
| D | 2.87 / 2.71 | 3.51 / 3.65 | 2.84 / 2.94 |
| J | 5.97 / 5.74 | 5.83 / 5.94 | 3.87 / 4.08 |
| G3, primary | 5.82 / 5.84 | 5.48 / 5.63 | 3.67 / 3.95 |
| F+2 | 5.82 / 5.71 | 5.60 / 5.72 | 3.63 / 3.78 |
| F+3 | 5.97 / 5.68 | **5.41 / 5.51** | 3.74 / 3.82 |
| M1 | 5.58 / 6.00 | 5.61 / 6.04 | 3.75 / 3.80 |
| M2 | 5.50 / 5.76 | 5.47 / 5.76 | 3.76 / 3.74 |

G3 vs D on fresh late windows: **+1.974 pp both times**, just inside
the limit. Old late +2.947/+3.133 pp, outside both times and worse than
J on shuffle 2. Visit RMSE +7.03/+7.62 cp vs D. None of the ten fits
passed all the conditions, even considered individually. F+3, Astra's
second suggestion, won the fresh late metric by **0.096 pp** over G3.
No runner-up rescue or player inference.

| Router | Base picks → add old initial flip rate | Mean regret pp, before → after |
|---|---|---:|
| H | G3 twice → F+3 twice | 0.0958 → 0 |
| Jev | M2 twice → G3, M2 | 0.1547 → 0.1252 |
| Gemini Decision 2 | F+3 twice → F+3, G3 | 0 → 0.0479 |
| Astra | F+3 twice → F+3 twice | 0 → 0 |

Uniform regret 0.1635 pp. H+ broke an exact tie by display order. It
improved fresh late in both shuffles but worsened fresh ordinary in one
by 0.068 pp; model mean regret rose 0.0516→0.0577 pp. No missing picks.
The permutations are order checks, not independent challenges.

## D26 · Can an unfinished iteration give time back?

[Lock](pilot/cash.md) · [512 legal histories](pilot/cash/panel.json) ·
[writer slots and nominations](pilot/cash/seal.json) · [all prices](pilot/cash/result.json).
**Park the single early-stop rule.** The normal search had already
stopped on 188 histories. On the other 324, a poll at 76,800 counts could
interrupt the search. Use the usual unwind and salvage, including a
different alpha-raising move if its score reaches the last completed
score. A separate capped stock search verified the move actually submitted,
score, depth and count. All observed iterations matched stock. This is the
real SprintAD stop logic with one synthetic tick per count, soft/hard
102,400/204,800. It doesn't value the later use of the time.

| Stop rule | Fires design / transfer | Saved % | Changed moves / 256 | Utility % |
|---|---:|---:|---:|---:|
| Always at poll | 159 / 165 | 31.204 / 31.543 | 38 / 31 | −28.712 / −16.709 |
| Completed only `Ac` | 6 / 2 | 1.717 / 0.638 | 0 / 2 | +1.717 / −2.475 |
| Live `Fi` (primary) | 35 / 49 | 4.822 / 7.006 | 0 / 5 | +4.822 / −0.777 |

`Ac`: at least two stability increments but the winning subtree took
less than 40% of the last iteration including retries. `Fi`: the latest
move to raise alpha in the unfinished iteration is the completed winner,
and no non-first move has yet triggered full-depth verification or a
full-window re-search at this depth. `Fi` saved 1,252,717 / 1,843,551
counts; random stopping at equal expected savings would change 5.87 /
6.89 submissions. Pricing each difference at 409,600 counts, the transfer
result misses both the positive-utility and ≤1.5% changed gates. The
≥4% savings gate passed twice. A changed move may be better or worse.

Sol, single prices → pair prices: `Gi, Fi` → `Fi, Gi`. Astra: `Fi, ij` →
`Fi, Gi`. The training winner was `Fi` in every case, identical to the
exhaustive solve. **Revert pair prices**; those are duplicate nominations.
Keep access to unfinished facts for study: live beat completed-only on
transfer. Post hoc, all five differences (rows 3, 31, 97, 169, 216)
followed zero stability increments, four after a warm-up. Even `Gi`,
requiring a score within 8 cp or better, kept all five. No retuning.

## D27 · Can a refuted move identify a defense?

[Lock](pilot/replies.md) · [observations](pilot/replies/) ·
[pre-transfer choices](pilot/replies/seal.json) · [all outcomes](pilot/replies/result.json).
**Park the extra quiet. Keep the verification ply for further study.**
At a shallow discard, we still know which capture actually refuted a
previous sibling. Neither a TT move hint nor a cutoff without a searched
move qualifies. The victim can move away, another piece can cover it,
or we can threaten the attacker. Try at most one move. Charge 100 counts
per reversal or cap, credit 100 per persistent new cutoff and subtract
all nominal trial counts. Exclude credit if the parent eventually cut
anyway. These are isolated local decisions, not time saved or wins.

| Rule | Design now → +1, net units/100k | Transfer new | Survived +2 | Reversed | Net/100k |
|---|---:|---:|---:|---:|---:|
| Escape `E` | +4.795 → −4.371 | 632 | 300 | 332 | −3.429 |
| Escape else threaten king `EK` | +4.810 → −4.538 | 638 | 302 | 336 | −3.563 |
| Pass (primary and restricted) | 0 → 0 | 0 | 0 | 0 | 0 |

On 128 + 128 D26 histories, 21,068 + 20,815 offers passed independent
path, reply, suffix, choice and move checks. The stock iterations and
submissions matched. `EK` won the immediate comparison but only 304/715
new cuts survived +1. Both deeper design nominations were already pass
before transfer. On transfer, `EK` spent 28,714 counts (0.319%); warm
142/284 survived, cold 160/354. Five roots supplied 44 confirmations.
Only 20 roots netted positive. All 25 active lists lost, including best
non-pass `K` (−2.010). We priced neither the scans nor the extra writes.

All three routers picked `E` in both orders without +1 evidence. With
it Gemini Decision 2 and Astra passed twice each; Jev stayed with `E`.
Mean regret 3.429 → 1.143 vs uniform 2.721. Keep the extra evidence on
menus too. This is one example of avoiding a loss, with +2 persistence
as the target, not a general model ranking.

## D28 · Can a row also pay for its inverse?

[Lock](pilot/edges.md) · [traffic](pilot/edges/traffic.json) ·
[all prices](pilot/edges/solve.json) · [author grading](pilot/edges/cards.md) ·
[guest selection](pilot/edges/nomination.json) · [confirmation](pilot/edges/result.json).

**One operand instead of two.** A lazy update carries `piece:from`,
`placed:to` and `victim:at` as three aligned big-endian words already.
P uses these as direct addresses after the view XOR and two doublings.
G precomputes `W[to] − W[from]` at boot so each of 48 packed additions
replaces two memory operations. Q stores a nonpawn edge only once:
subtract that row on the return trip. The address or its arithmetic
negative selects the operation; recover the positive pointer before
reading. The two mirrors disagree on direction on 1,589,324 of 1,938,248
ordinary nonpawn steps. Decide separately. Subtract the actual victim
even on en passant. Pawn moves to a back rank miss by construction,
so all promotions, including captures, use P.

**Price at consumption.** On 248 unchanged searches, count a move only
if a later read walks the dirty slot on the two-view path. Reconstruct
the move before mutation, verify each view against empty-board geometry
and check each root's total against D20b. All traces agreed. A directed
knight-only bank costs 130,564 bytes with P and *loses* 0.042/0.147/0.102
pp of D16 time vs P once every miss pays. The full directed bank needs
956,804 bytes. Interleave two origin rows in the target squares' 0x88
holes and share inverses: the full set now fits under 614,400.

| Arm | Bytes | Ordinary steps covered by bank | Predicted / measured ordinary saving vs D16 | Ordinary / late / second ticks |
|---|---:|---:|---:|---:|
| P direct | 16,384 | 0 | 0.659 / 0.767% | 693,957 / 937,229 / 738,867 |
| G directed PNBR | 531,076 | 2,050,633 | 1.854 / 2.071% | 684,838 / 931,409 / 729,564 |
| Q inverse PNBRQK | 604,676 | 2,682,022 | 2.196 / 2.460% | 682,113 / 926,376 / 726,134 |

45/64 G and 64/64 Q masks fit. Nominated by modeled ordinary net before
timing; no mechanical retry. **Retain inverse sharing.** Q saved
0.390/0.534/0.461 pp of D16 time over G and 1.707/1.158/1.723% over P.
All but 3,258 of 2,685,280 ordinary steps hit. Gains vs D16 were
2.460/1.640/2.482%. One late root (index 33) cost one more tick than
D16; none cost more than SprintAD.

**Revert adding a priced incumbent.** Both Sol and Astra found the
same sharing rule with and without it: 2/2 usable in each condition,
one mechanism. The operator had already specified Q. Authors separately
suggested *keeping* bit 31 on the pointer and relying on the physical
bus width. No credit for that unmeasured shortcut. The common tariff
correctly predicted order but understated the gain on every workload.

**Implementation checks.** [Constructor](edge_boot.h) and
[assembly generator](edge_build.py) operate on private copies of D16.
P/G/Q all passed the full handoff, nine short checks, 203 JIT submissions
and 96 on the second workload. Clean boot checks included the original
AD rows, 768 pointers, G3 keys, W2 offsets, and for each bank 49,152
source/target combinations. [Q](pilot/edges/Q-audit.json): 3,904 vectors,
3,668 reverse uses, 41,580 misses. The interpreter diagnostic compares
the entire slot pair on carry-sensitive values for 15,112 transactions
× four mirror combinations per arm. G and Q also passed all 60,448 with
the root forced null. Compare [linked bytes and boot data](edge_check.py)
before trusting the [separate diagnostic](edge_check.h).

P/G/Q published the full 1,572,864-byte TT at 1,432/1,567/1,609 ticks
including bank construction (D16: 1,430). Q left 7,168 installed bytes
and observed 279,386 free heap bytes, just 17,242 above the gate, with
42,144 stack slack. Future RAM proposals have to price what they displace.

**Accept Q for exact development.** The interpreter matched all 299
submissions. It took 682,115 / 926,378 / 726,135 ticks, just +2 / +2 /
+1 vs JIT. Against the D16 interpreter, ordinary saved 17,201 ticks
(2.460%) and late 15,442 (1.640%). A fresh-root build reproduced both
the clean and diagnostic applications, linked kernel, short checks,
boot readback and both update paths. The D17 games used D16, not Q.

## D29 · Does the exact package close the gap to 3.2?

[Lock](pilot/benchmark.md) · [starts](pilot/benchmark/panel.json) ·
[Q turns](pilot/benchmark/Q.json.gz) · [R turns](pilot/benchmark/R.json.gz) ·
[by-opening contrasts, transitions and audit](pilot/benchmark/result.json).
**No. Stop before a direct increment screen.** One look after both runs;
no extension. Q's interval against 3.2 lies below 50% here. The interval
for the increment still includes zero: neither evidence that Q helped
nor a conclusive loss attributable to the speed change. No promotion.

| Against 3.2 | White W/D/L | Black W/D/L | Pairs at 0/½/1/1½/2 points | Score | Margin pp [paired 95%] |
|---|---|---|---|---|---|
| Q, `d28-Q` | 12/29/23 | 8/32/24 | 6/25/24/8/1 | 50½/128 | −10.55 [−16.09, −5.01] |
| R, SprintAD | 23/23/18 | 6/33/25 | 4/19/30/9/2 | 57/128 | −5.47 [−10.97, +0.04] |
| Q minus R | | | 17 better, 21 tied, 26 worse | −6½/128 | −5.08 [−11.77, +1.61] |

Paired SE for Q−R 3.35 pp. Six-ply cluster bootstrap 95% intervals in
row order [−16.02, −5.08], [−10.94, 0.00], [−11.72, +1.17]. No caps,
so neither pessimistic test changes the result. Terminations Q / R:
67 / 72 mates, 48 / 47 repetitions, 6 / 3 fifty-move claims, 7 / 6
insufficient material. **Keep matching the opening and opponent for
precision on this task**: estimated variance ratio 0.734 [0.524, 0.989]
vs independent means. The upper endpoint only narrowly cleared the rule.

TWIC 1613 supplied 4,907 games; 15,346 prior symmetry keys excluded.
Skipped 24 short and 1,179 overlapping games in the shuffle. The 64
remaining sampled ten-ply prefixes favor rarer openings. Reuse D17's
fresh-emulator cyclic driver and verified symmetry control. Opponent
engine files matched archived `be3baf4`. Both runs passed independent
refereeing and every recorded stop replayed on the host. No illegal
move, flag or missing first reply. No sealed panels involved.

**The speed change reached the clock.** On the first 128 comparable
decisions, Q delivered 10,453,746 counts in 1,286,722 ticks vs 10,222,190
in 1,310,362. Throughput +4.14% (+4.24 White, +4.05 Black). Seven stops
went deeper; just two first moves changed. All 1,318 common-history S
turns matched exactly. Up to the first different stop, 884 comparable
searches agreed at 77,124,697 counts per disk; Q used 9,341,954 vs
9,746,860 debited ticks (4.15% saving). In 127/128 legs, stops first
differed at absolute ply 11–61 (median 24), moves at 11–63 (median 29).
One leg never diverged.

Across different positions Q / R delivered 543.42 / 521.07 counts per
nominal second, mean completed depth 12.39 / 12.41; S reached 13.84 /
13.65. Q / R reached or exceeded hard time on 884/8,838 and 932/8,465
turns. Worst full debit over hard across both players was 15 / 17 ticks,
delivery at most five. Minimum post-debit balances **before** any credit
on moves 38, 39, 40, 41 across both players and cycles: Q row 7,182 /
4,394 / 1,829 / 413,172; R row 9,239 / 4,679 / 1,939 / 413,951.

## D30 · Does the timing result travel?

[Lock](pilot/cross.md) · [driver](cross.py) · [MAME mailbox](cross.lua) ·
[full records](pilot/cross/) · [comparison](pilot/cross/result.json).
**Yes for the speed ranking.** Strict Max Plus matched all 203 fixed
submissions per arm. MAME 0.277 booted private copies of both real disks
with 4 MiB and the same v3 ROM, recognized the full TT and Q's live
inverse bank, and matched 13/13 submissions on all three boots. The
external subset, especially its two late histories, has a different
mix than the full suite. Compare only corresponding columns.

| Elapsed search ticks R → Q | Ordinary | Late |
|---|---:|---:|
| Strict Max Plus, 56 / 96 | 711,148 → 682,115 (4.083%) | 957,175 → 926,378 (3.217%) |
| Production Max Plus, 7 / 6 | 86,010 → 82,572 (3.997%) | 71,421 → 68,636 (3.899%) |
| MAME, same 7 / 6 | 81,654 → 78,393 (3.994%) | 67,807 → 65,163 (3.899%) |

External minus production saving −0.00353 / −0.00011 pp. All 13 faster.
An extra 37 settling frames on R changed two searches by opposite single
ticks in each suite. No aggregate drift. Frames and low-memory ticks
agreed across all 39 commands timed, delivery 0–2 ticks per search.

**Keep the one-factor MAME estimator for study.** Four R cold searches
predicted `MAME ≈ 0.949348 × production ticks` at this mix. On the other
nine R and all 13 Q searches summed absolute error fell from 13,258 to
13.97 ticks. The obvious post-hoc alternative, multiplying by 0.95 to
undo Max Plus's clock scaling, gives 159.6 ticks. Close relative agreement
is useful here; it does not settle how a physical Plus shares RAM with
video. No clock adjustment for games.

## D31 · Which neurons should share a branch?

[Lock](pilot/lanes.md) · [observer](lanes.h) · [solver](lane_solve.py) ·
[sealed layouts and programs](pilot/lanes/nomination.json) ·
[predictions](pilot/lanes/result.json). **Keep the second use of the
comparison flags.** This is a deterministic search with operator-supplied
primitives. No new model calls. The best program under one layout can
favor quite different operands from the next program.

The observer counted 3,702,577 evaluations on 128 D26 design histories.
For every neuron pair it measured how often the two sums were negative,
zero, inside 1–127 or above 127, adding the two views. It checked these
joint counts against independent scalar branch counts. Eight control-flow
graphs supplied 3,348 layouts and 2,672 cost vectors after pruning within
each graph. On each of the 1,128 edges, choose the cheaper orientation
and program, then cover the 48 neurons with 24 disjoint edges at minimum
cost. Also solve without the extra long constant. Integer blossom and
binary MILP agreed on the personalized minimum costs. Ties: first
minimum per catalog order, smaller index low on equal price, solver's
returned optimum, then clocks, total bytes and plan order across options.

The contrast is **G** (sign and clamp separately) vs **G+** (also allow
two branches on one comparison). For example, `CMP.W D3,D0` with D3=508
can send unsigned 0–508 straight to a table load. On all other inputs
the same flags tell signed overflow past 508 from negative values.
Fold a negative low lane's borrow into displacement +3 on the high load;
on saturation read a fixed word at +510. No chosen pair needs the long
comparison. Nine G+ pairs reuse flags when high is absent, 15 on both
paths. Five distinct programs, 68–70 bytes each.

| Predicted % of Q time saved after freezing | Ordinary | Late | Second |
|---|---:|---:|---:|
| Random / frequency order, old code | 0.044 / 0.057 | 0.012 / 0.020 | 0.037 / 0.051 |
| Orientation / greedy / matching, old code | 0.070 / 0.084 / 0.104 | 0.021 / 0.010 / 0.039 | 0.063 / 0.071 / 0.091 |
| Unroll alone | 0.285 | 0.180 | 0.283 |
| G, original pairs / matched shared / matched individual | 1.052 / 1.233 / 1.276 | 0.492 / 0.540 / 0.552 | 1.010 / 1.176 / 1.214 |
| G+, same three controls | 1.498 / 2.117 / **2.148** | 0.500 / 0.764 / **0.791** | 1.413 / 2.000 / **2.032** |

The shared-program control captures most of the benefit. Personalization
adds 0.030 / 0.027 / 0.033 pp over that control. Reusing flags adds
0.871 / 0.240 / 0.818 pp over matched G. On ordinary visits, **low alone
positive** rose from 24.45% in Q to 61.00% in G+, while high alone fell
from 31.90% to 3.92%. Matching Q by itself instead raised the frequency
of two positive lanes from 15.96% to 27.18%. Re-price the data order
whenever the program changes. The 248 validation searches are exposed
engineering fixtures, not independent evidence of discovery transfer.

## D32 · Do the parts pay together?

[Lock](pilot/joint.md) · [export and assembly](joint_build.py) ·
[boot and link checks](joint_check.py) · [exhaustive interpreter](joint_pair.c) ·
[guest checks](joint_time.py) · [decision](pilot/joint/result.json).
**Yes. Retain `d32-J` for exact development.** All four disks built
without a correction. The clean application moves the Huffman codewords
within each input row, B0, both output roles and all bends together. The
boot loader now generates the D28 bank directly in the new order. There
is no shuffle in search. The new readout runs one 24-pair body twice,
exchanging the accumulator pointers between views.

| JIT, ticks (% saved vs Q) | Ordinary | Late | Second |
|---|---:|---:|---:|
| Q, D28 parent | 682,113 | 926,376 | 726,134 |
| P, J's order alone | 681,633 (0.070%) | 926,168 (0.022%) | 725,686 (0.062%) |
| B, J's code alone | 679,358 (0.404%) | 923,297 (0.332%) | 723,055 (0.424%) |
| G, joint without dual comparisons | 673,323 (1.289%) | 921,208 (0.558%) | 717,226 (1.227%) |
| **J, joint G+** | **667,308 (2.170%)** | **918,891 (0.808%)** | **711,201 (2.057%)** |
| Interaction (P+B−J−Q)/Q, pp | **1.696** | **0.453** | **1.571** |
| J vs G, pp of Q | 0.882 | 0.250 | 0.830 |

11,570 of 14,805 ordinary ticks saved arose **only when the two changes
were combined**. This is an interaction of the specific working halves;
D31 separately prices retuning either half. J's saving exceeded prediction
by 0.023 / 0.017 / 0.024 pp. J vs Q: 56/56 faster ordinary, 80/96
faster late, 95/96 faster second; remaining positions tied.

The [linked J audit](pilot/joint/J-audit.json) and [G audit](pilot/joint/G-audit.json)
checked ten distinct pair programs × 268,402,689 inputs. The verifier
interprets the opcodes and actual flags, requiring each nonzero symbolic
word exactly once, legal even reads, both pointer advances and every
nominated path price. B's entire readout matched J's and P matched D03.
Inverse permutation restored every original AD coefficient and all
98,304 LUT words. Worst conservative accumulator magnitude 6,354.
Checked the booted LUT, biases, bucket pointers, packed weights, all
49,152 edge cells, linked update, make, picker and W2. J also passed
60,448 interpreter transactions with the bank and 60,448 with it forced
off. All arms passed the full handoff, short checks, host traces and
299 JIT submissions. J leaves **6,144 installed bytes** free (2,048 over
floor), full 1,572,864-byte TT, 278,170 observed heap free and 42,144
stack slack. TT publication in 1,609 ticks. The separate instrumented
disk has only 3,584 free bytes and is used solely for the update test.

[J interpreter](pilot/joint/J-interp.json) matched all 299 submissions
in 667,309 / 918,891 / 711,202 ticks on the three workloads. [Strict
JIT](pilot/joint/J-strict.json) matched all 203 cases, 667,309 / 918,891.
[MAME](pilot/joint/J-mame.json) matched all 13 D30 stops, saving 2.179%
and 1.143% over Q vs 2.176% and 1.151% on the corresponding production
subsets. All faster, zero frame drift, seven delivery ticks. Keep D30's
factor for estimating MAME at this mix: summed absolute errors ordinary /
late were 4.92 / 8.57 ticks vs 51.25 / 35.70 with 0.95 and 4,090 / 3,428
without scaling. A fresh root reproduced the application and audit.
These are fixed-work improvements. D29 stays closed; no strength or
physical-machine result for J.

## D33 · What did the reduced scout buy?

[Lock](pilot/scouts.md) · [observer](scouts.h) · [trace checks](scout_data.py) ·
[nominations](pilot/scouts/seal.json) · [outcomes](pilot/scouts/result.json).
**Park the skip family.** On the last 128 histories of each D26 block,
observe only a legal, nonchecking, ordinary quiet outside the special
prefix in a non-PV search at depth 3–7. The 1,364,173 / 1,358,314
opportunities include nested moves. Of 29,091 / 24,215 scouts above
alpha, just 6,529 / 5,938 still beat it at full depth. Another 14 / 16
retries stopped. All iterations and submissions including warm-ups
matched D26. Checked sibling state, reductions and nesting throughout
and replayed 1,435 / 1,420 sampled legal paths independently.

For each rule, count only the outermost selected searches including
their retries. Compare pricing a skip with just the first result versus
following the retry. Credit up to 64 counts of completed fail-low work,
subtract 8 if it raised the best score, charge 128–2,048 for losing a
cutoff. These are prices on a fixed tree, not measured time savings.
Both the 1,161 current-node rules and adding 1,608 sibling rules chose
`I` (static at least 64 below alpha) at the cheap price and `EF` (three
or more prior quiet slots, nonpositive history) at the verified price.

| Verified price, design / transfer | Actions | Fail-low work % | Net % | Lost cuts per 1,000 |
|---|---:|---:|---:|---:|
| All | 1,259,333 / 1,263,628 | 29.84 / 29.20 | 5.17 / 6.11 | 4.11 / 3.81 |
| `I` | 644,418 / 631,234 | 7.50 / 7.31 | 6.39 / 6.08 | 0.048 / 0.062 |
| `EF` primary | 1,079,893 / 1,072,559 | 23.19 / 22.33 | 9.09 / 9.23 | **2.77 / 2.53** |

`EF` netted positive on 121 / 119 roots. On transfer the net was
+446,880 warm, +383,818 cold; +352,318 at plies 40–120 and +478,380
outside. But it lost 2,995 / 2,717 cutoffs, over the limit of two per
thousand on both blocks. `I` lost 31 / 39. **Revert verified pricing
as selector** despite +3.143 pp transfer net: the risk rose. No benefit
from sibling facts. The cheap-price shortlist left out `EF`; both
prices chose `I` from the shortlist, so no router calls. No substitution
or repeated-policy trial. A separate chronological sweep reproduced
all 2,770 scores including pass at both prices on five design roots.

## D34 · Can an intermediate depth filter the false alarms?

[Lock](pilot/rungs.md) · [fork](rungs.h) · [accounting](rung_data.py) ·
[seal](pilot/rungs/seal.json) · [all scores](pilot/rungs/result.json).
**No qualifying rule.** Leave every first scout in place. If it beats
alpha with a reduction of at least two plies, try one ply deeper (A) or
one ply below full (B). Stop on a fail-low by at least 0, 8 or 32 cp;
otherwise still pay for full depth. Price the continuation by actually
running it after the intermediate search, including its changes to the
tables, history and move ordering. Restore the original state and run
stock. Reproduced both complete D33 event streams by digest, including
every submission, and matched 162 / 147 extra full-retry controls.

There were 9,417 / 8,345 opportunities (13 / 8 original stops). Overlap
now starts **after** the first scout. The constant policies covered
8,399 / 7,526 completed-stock actions. All six had negative actual net on
both blocks. Risk counts a change of cutoff direction either way or a
new stop, per completed-stock action. Limit 2%. Prices charge for
changed best scores too; no credit on an interrupted original.

| Transfer, actual continuation | Completed | Lost / gained cuts | New stops | Risk | Net % |
|---|---:|---:|---:|---:|---:|
| A, 0 | 7,526 | 555 / 18 | 2 | 7.64% | −0.964 |
| B, 0 | 7,526 | 466 / 35 | 2 | 6.68% | −2.445 |
| `A0:DS`, unconstrained | 4,412 | 203 / 10 | 0 | 4.83% | +0.361 |
| `A32:Rv`, constrained assuming unchanged continuation | 2,539 | 36 / 16 | 0 | 2.05% | −0.420 |
| Pass, primary | 0 | 0 / 0 | 0 | 0 | 0 |

`DS` means parent depth ≥5 and first scout depth one. `Rv` means
reduction ≥3 and first advantage ≤16. For the latter, assuming the full
retry stays the same priced transfer at +5,198 counts. **Thirty cutoff
directions changed on continuations that still went to full depth.**
Actual net −37,830. Enforcing risk before selection with actual prices
left no positive active rule on design. All three nominations therefore
earned zero after the transfer risk test. Neither selecting under the
constraint nor paying for continuations earned the required +0.1 pp;
retain the discrepancy as a diagnostic. Even the best admissible
transfer hindsight rule covered only 83 completed actions (+0.015 pp).
Stop here. No player change or inference about games.

## D35 · Which history actually blocked reuse?

[Lock](pilot/bridge.md) · [reader incident](pilot/bridge-footer.md) ·
[observer](bridge.h) · [reconstruction](bridge.py) ·
[selection](pilot/bridge/seal.json) · [decision](pilot/bridge/result.json).
**Park the pass bridge. Fund a compact history experiment.** D12 put a
whole path in `reset_or_pass` even if the last reset was many moves ago.
Only 3,209 of the 175,513 ordinary counts covered by that AB bin had an
immediate virtual endpoint. Looking across all bins, even the most
permissive proposed bridge B covers less than 0.12% on both ordinary
workloads. Most missed work involved two real positions.

| Gross % of search counts, direct AB and q cutoffs | Ordinary | Late | Second |
|---|---:|---:|---:|
| All refusals | 4.271 | 19.632 | 2.429 |
| Either endpoint immediately post-pass | 0.129 | 1.152 | 0.131 |
| B: clean word, both clocks, self and predecessor tests | 0.118 | 0.603 | 0.120 |
| Real, source draw still required | 0.883 | 8.037 | 0.338 |
| Real, clock crossing | 0 | 0.013 | 0 |
| Real, predecessor hit in 4,096 bins | 0.291 | 2.227 | 0.079 |
| W: remaining real refusals | **3.219** | **11.498** | **1.940** |
| W span 1 | 0.692 | 2.815 | 0.455 |
| W span 2–3 | 1.859 | 6.535 | **1.253** |
| W span ≥4 | **2.085** | **7.034** | 1.085 |

Each row is a separate interval union, including observed prefixes of
interrupted calls. Rows can overlap. D12's two original AB streams
matched by digest. The footer repair used the saved observations; all
248 searches matched through every iteration. W's 45,125 / 312,368 /
23,120 events covered 184,583 / 1,011,732 / 119,525 counts. Of this, q
alone covered just 147 / 1,042 / 171. Even recovering all of W would
allow about 479 / 1,679 / 282 extra clocks per remaining count at J's
mean prices. This screen assumes a fixed tree and free certificates.
The shadow cannot authorize a single bound import by itself.

**Revert ranking by ordinary union.** It chose spans ≥4; frequency chose
2–3. The larger ordinary wins reversed on the second set (−0.168 pp for
the union selector). Keep union for accounting. W qualified on the
late-led gate only. B's longer spans bought just 0.003 / 0.142 / 0.007 pp
over the short test; neither version goes forward.

## D36 · Can the move directory give memory back?

[Lock](pilot/loom.md) · [inputs](pilot/loom/inputs.json) ·
[requests and replies](pilot/loom/writers/) · [selection](pilot/loom/seal.json) ·
[all 96 prices, offsets and checks](pilot/loom/result.json).
**Yes in the model: 154,768 bytes.** J had just 16,026 observed heap
bytes above the floor. A 4,096-bit signature in each TT slot would cost
64 MiB. Aim for a 128 KiB auxiliary store by repacking a different table:
the boot-time directory for neural mover differences.

The update already knows it has a genuine geometry. Each piece and
origin needs only its possible destinations. Slide each row to the first
offset where those cells are free. Generate the other color's offsets
by reflecting the origin **and** placement. Preserve signed pointers to
all 3,904 vectors and direct fallback through a shared zero row for
promotions. With just 384 shorts the boot code can set all row pointers;
the 68000 still indexes by the raw destination. The packing law and key
grammar were supplied. Models proposed one executable ordering each.

| Program (keys in priority order) | Direct bytes saved | Best after one swap |
|---|---:|---:|
| G, `-N +T` | 151,680 | 151,680 |
| G2, `+T -D -N` | 153,616 | 153,744 |
| Sol, `-N -S -D +T` | **154,768** | **154,768** |
| Astra, `+T -N +F` | 153,464 | 153,464 |
| Sol+, `-N +T +R -X -F` | 152,872 | 152,896 |
| Astra+, `+T -N +R +X` | 150,888 | 151,192 |

All used `QRBNKP`, yet every ordering and layout was distinct. File
order saved 138,176, seeded random 151,008. Sol sorted by most targets,
widest span, most different within-row spacings, then type. Width 5,230
gave 41,840 bytes instead of 196,608. The gain over the best expanded
deterministic program was **1,024 bytes**. Revert exposing leave-one-type-out
prices here (−1,896 / −2,576 bytes). Revert the swap neighborhood as a
default: zero gain over best direct. Both the direct and three-probe
selectors picked Sol, regret zero vs 1,810.7 bytes uniform. No router
calls. A single ordering task cannot rank reasoning models.

Independent geometry, first-fit checks, decoded J vector digest and all
three D28 traffic arrays passed. Off the promised domain 27,022 lookups
alias real entries. Failing to rotate the Black origin collides at cell
9,767; using the start of the packed plane for promotions would give
`a7a8` a queen's difference at cell 112. These are testable failures
of partial transformations. Take the layout to a real boot check.

## D37 · Can a real disk spare 128 KiB?

[Lock](pilot/spool.md) · [constructor](spool.h) · [build](pilot/spool/build.json) ·
[reader correction](pilot/spool-reader.md) · [audit](pilot/spool/audit.json) ·
[handoff](pilot/spool/handoff.json) · [decision](pilot/spool/result.json).
**Keep `d37-P` for memory experiments. Keep J for speed.** A single
564,592-byte allocation supplies 433,520 bytes for the packed bank and
131,072 actually reserved. Compared to J, 23,696 bytes less requested;
22,702 more free at the observed heap minimum. The 819,200-byte disk had
5,120 installed bytes free, the full 1,572,864-byte TT, 42,144 stack
bytes of slack and 1,607 ticks to TT publication.

The host, book, network and assembly stayed identical. The two fast
update entries exclude castles via `rk_pc`. Generated moves and validated
ordering hints supply the geometry; the packed cell cannot check it.
Reconstruction covered every byte, including unused targets and origins,
all 768 dense addresses, all 3,904 positive and 3,668 negative pointers,
44 promotion geometries and the zero tail. The first reader passed that
comparison, then required the old count of impossible misses. Used the
one correction on that enclosing reader; no second production build.
Both boots passed. Interpreter diagnostic: 60,448 updates with bank and
60,448 forced fallback. On a separate production boot the nonzero pattern
in **every** reserved byte survived all nine submissions.

| 299 fixed-work submissions per core | Ordinary | Late | Second |
|---|---:|---:|---:|
| JIT ticks (P − J) | 667,307 (−1) | 918,891 (0) | 711,201 (0) |
| Interpreter ticks (P − J) | 667,310 (+1) | 918,891 (0) | 711,200 (−2) |

All submissions matched SprintAD. The three short limits also tied J.
Fresh-root reproduction passed including the diagnostic and tail checks.
**Keep exhaustive address verification.** Of 10,588 possible single-cell
faults, 3,000 touched no promised lookup. Pooled traces detected 7,312
of 7,588 consequential faults, missing 276. Independent transaction
enumeration reached exactly those 7,588 cells in 120,192 reads, allowing
for 704 first-view misses. These are address sets, not observed failures.

## D38 · Does a second signature survive the first import?

[Lock](pilot/weft.md) · [forced-root incident](pilot/weft-forced.md) ·
[observer](weft.h) · [reader](weft_data.py) · [prices](weft_score.py) ·
[design seal](pilot/weft/seal.json) · [decision](pilot/weft/result.json).
**Park this table.** On the unmodified search, maintain a 32-bit mask
alongside the usual 12-bit multi-key mask. Publish to a 16,384 × 8-byte
directory tagged by *physical slot*. Follow the actual score writer
through replacements, move-only updates and imports. Require an exact
tag and eligible stored depth. Check the writer serial separately. If
a child lacks its auxiliary mask, assume every bit could be set. L
instead reconstructs every compatible low bin from the compact mask.

Independent I checks a different slice of each hash. X uses the same
slice but rejects only if **one and the same eligible predecessor** hits
both masks. The old mask can clash with yesterday's position, the new
one with an earlier position, without any possible repetition. Y tries
a different shift. Neither immediate pass endpoints, special words,
singletons, q cutoffs nor static substitutions earn new permissions.
All three complete D35 streams matched. Checked every publication,
import and proposal against a 4,096-bin shadow, then reconstructed scans
from saved predecessor keys. No proposed bound entered the search.

| X, minimum stored depth 1 | Ordinary | Late | Second |
|---|---:|---:|---:|
| Eligible / resident | 38,087 / 36,088 | 240,342 / 223,583 | 18,887 / 18,025 |
| Would return / interrupted | 21,269 / 2 | 85,662 / 3 | 10,805 / 1 |
| Completed union, counts | 75,165 | 357,003 | 55,019 |
| Additional counts if imports perfect | 1,238 | 7,456 | 793 |
| Roots with work | 56 | 91 | 93 |
| Gross % | 1.311 | 4.057 | 0.893 |
| Stack / writes / imports / probes, pp | .466 / .092 / .051 / .031 | .617 / .136 / .108 / .360 | .473 / .089 / .048 / .014 |
| Net % | **0.671** | **2.836** | **0.270** |
| Double cost, net % | 0.031 | 1.615 | −0.353 |

Price all actual operations including failed probes and nested work.
Value only completed intervals at J mean clocks/count. These are
fixed-tree estimates. Both rankings chose X1 out of 15 plus pass.
Revert adding lossy imports **as a selector**, keep measuring them.
Keep the joint-predecessor grammar over the restricted I1 winner
(+0.206 / +1.368 / +0.114 pp net). The second block missed both 0.40%
net and break-even at double cost. No dynamic extension or game claim.

The first reader stopped because late root 79, `f8e7`, has one charged
count but zero proof starts. The [same producer](pilot/standalone.md)
had surprised D20. Reused the captured searches. Added [an explicit
preflight](short_roots.py) that replays the fixtures and independently
checks every such submission against the legal set.

## D39 · Can search return its evidence with the score?

[Lock](pilot/parcel.md) · [code generator](parcel_build.py) ·
[wire format](parcel.h) · [trace](parcel_trace.py) · [linked checks](parcel_check.py) ·
[sealed choices](pilot/parcel/seal.json) · [comparison](pilot/parcel/nomination.json) ·
[decision](pilot/parcel/result.json).
**Keep the packed return as a design option; park the disk.** The parent
needs just the last child proof. Keep the partial union in its own frame
and pass zero instead on a cutoff. Return the child's score and proof
together in one 32-bit register. Negate only the score. Reuse the original
table, including special draw/clock cases. There is no new acceptance.

| Proof channel | Recursive + merge bytes | Short ticks | JIT ordinary | Late | Second |
|---|---:|---:|---:|---:|---:|
| B, D37 array throughout | 13,658 | 16,046 | 667,307 | 918,891 | 711,201 |
| M, local union, indexed return | 13,916 | 16,064 | 667,900 | 918,045 | 711,716 |
| L, single return latch | 13,726 | 16,039 | 667,001 | 917,623 | 710,673 |
| P, proof high | 13,672 | **16,005** | **665,659** | **915,537** | **709,229** |
| H, score high | 13,700 | 16,019 | 666,234 | 916,411 | 709,850 |

Both packed channels beat the best working control L by ≥0.10 pp on
each ordinary workload, also saving late. P saved 0.246963 / 0.365005 /
0.277277% vs B. The first needed 1,669 ticks and saved 1,648. No other
nomination, interpreter timing or player change. The old B audit and
timings come from D37.

The forced-root check ran first. Per arm, all 248 host submissions and
iterations, **20,695,975** recursive returns (3,847,951 live nonzero
contexts), 4,197,112 actual score writes, 323,368 slow polls and three
independent shadow reports matched B. Compared chronological digests;
ignored only the unused proof on abort. Two text anchors needed correction
while writing the generator, before the first build. All four builds
worked first time. Checked the linked merge including relocated table
and exits, all three D0.W readers, D37 boot data, both update paths,
patterned tail and full handoff. All four matched 299 JIT submissions
each. Minimum installed free 4,608 bytes, heap 300,372, stack slack
41,944, full TT and 1,607 ticks to publication.

**Keep nine short timings in both selectors.** Replacing size with
measured time changed B to P, reducing second-block regret by 0.2773 pp.
With size and descriptions alone Jev chose B/B, Gemini Decision 2 B/P,
Astra P/P. Adding ticks gave P/P for all. Mean regret 0.1386 → 0 pp;
uniform 0.1835. The simple minimum-ticks rule tied the models. The
two orders measure sensitivity, not independent discoveries. This was
one supplied set of alternatives and an exposed workload.

## D40 · Can two searches share one stack frame?

[Lock](pilot/threshold.md) · [writer packets](pilot/threshold/writers/) ·
[layout validation](threshold_wire.py) · [generator](threshold_build.py) ·
[chronology](pilot/threshold/G-trace.json) · [guest audit](pilot/threshold/G-audit.json) ·
[short selection](pilot/threshold/seal.json) · [results by disk](pilot/threshold/nomination.json) ·
[decision](pilot/threshold/result.json) · [rebuild](pilot/threshold/rebuild.json).

**Adopt G as the development reference.** It keeps J's neural arithmetic
and D37's memory layout. Put the depth and check flag next to each other
as two 16-bit arguments. The 68000 can test both in one `TST.L 16(SP)`.
If zero, jump straight to quiescence (Q). Those same four bytes now tell
Q to run the alpha-beta (AB) entrance first. Ordinary recursive Q gets
mode 1 or 2 directly from `make_move_search`. Both jumps reuse the
original return address. The caller removes the entire 20-byte block.

| Caller and argument format | Nine short ticks | JIT ordinary | Late | Second |
|---|---:|---:|---:|---:|
| B, unchanged D37 | 16,046 | 667,307 | 918,891 | 711,201 |
| C, tests at callers | 15,916 | 661,972 | 904,245 | 705,925 |
| W, new format only | 15,972 | 664,319 | 912,849 | 707,684 |
| G, gateway with long ply and null flag | **15,867** | **659,896** | **900,197** | **703,463** |
| SF, gateway with both narrowed | 15,901 | 661,245 | 902,382 | 705,075 |

G saved 1.111 / 2.034 / 1.088% vs B and virtually the same vs J.
The gateway plus shared frame added 0.663 / 1.377 / 0.594 pp over W;
the coordinated interface beat C by 0.311 / 0.441 / 0.346 pp. G never
lost a root vs either reference. Interpreter: **659,897 / 900,194 /
703,464**. The 819,200-byte disk has 4,608 installed bytes free, full
1,572,864-byte TT, 300,298 observed heap free, 42,608 observed stack
slack and 1,607 ticks through TT publication. [D43 games](#d43--did-g-win-more-points).

**Keep both logical counts.** Of 4,776,057 eligible AB starts, 30,226
returned before Q. The other 4,745,831 got a second poll opportunity;
only the duplicate repetition check goes away. There were 43 stops on
the AB charge and 48 on the Q charge. Checked depth zero (257,501 calls)
still goes through AB because it may extend. All four first builds
matched all three D39 return/write/poll digests and independent footers,
all iterations and submissions, and [14 boundary cases](threshold_cases.c).
Checked the actual argument loads, 18-byte gateway, both relocations,
recursive calls, D37 kernels, boot bytes, canary and both sets of 60,448
interpreter updates. Full handoff and 299 JIT submissions per disk.
A fresh root reproduced the host, application, traces and diagnostics.

**Counterexamples didn't help this time.** The operator provided the
one-test grammar. Sol and Astra each returned `BAZpdin` → `BAZpM`,
offset 14 with modes 0/1/2, with and without the bad-layout examples.
Four valid proposals, one additional binary. Each distinct gateway passed
65,536 independent stack simulations. The authors' smaller block saved
0.861% on the second workload, 0.227 pp behind G. Adding it never changed
the nine-search pick; second-block regret 0 vs 0.451 pp uniform. Retain
the short selector; revert F+ and the extra author step for this task.
No model routing calls. The agreement shows how a constrained packet
can make four paid attempts equivalent to one trial.

## D41 · Could the missing cycle even be played?

[Lock](pilot/orbit.md) · [independent key generator](orbit_keys.py) ·
[table proof](pilot/orbit/keys.json) · [observer](orbit_data.py) ·
[full-key paths](orbit_tree.h) · [scorer](orbit_score.py) ·
[design and seal](pilot/orbit/seal.json) · [decision](pilot/orbit/result.json).

**Fund one repeated-policy test of KD2:1.** D38 paid for a new signature
on millions of edges. Here a few thousand probes can instead ask about
the **difference** between the current position and a predecessor. The
score, move, 48-bit key and 16-bit proof stay in their original slots.
This study did not use a single extra score in search.

* A proof spanning at most two reversible plies can meet an odd-distance
  predecessor only in **one** step. K checks each blocking predecessor's
  low-word difference against a table for the current mover and castling
  state. Include rights changes and both castlings when rights remain.
  A missing bit rules out that return. A present bit vetoes reuse.
* For distance two the next two moves must undo the combined difference
  of the last two. With no root rights, and guards against EP and passes,
  there are 1,834 possible displacements per color, folding direction.
  **All 3,363,556 White/Black XORs were distinct.** Thus each side would
  have to undo its own displacement. D checks if the resulting intermediate
  key could be in the proof. Require *every* blocker to clear. Still rely
  on the original probabilistic 48-bit TT match.
* C and an independent Python reconstruction agreed on 58,720 transitions
  across all rights masks, and all 4,096 folded masks for T, the longer
  cycle alternative. K needs 32 KiB; D uses existing history. T adds 8 KiB.
  These are table sizes. Guest boot cost and linked size remain unmeasured.

| KD2:1, stored depth ≥1 | Ordinary | Late | Second |
|---|---:|---:|---:|
| Direct AB refusals | 51,583 | 406,732 | 25,055 |
| Proposed returns (interrupted) | 10,617 (2) | 50,836 (2) | 6,256 (1) |
| Completed union, counts | 45,084 | 263,435 | 33,526 |
| Roots with savings | 56 | 88 | 93 |
| Gross % | 0.7862 | 2.9937 | 0.5441 |
| Tariffs % | 0.0211 | 0.1729 | 0.0094 |
| Modeled net % | 0.7651 | 2.8209 | 0.5346 |
| Net at twice the tariffs % | 0.7440 | 2.6480 | 0.5252 |

**Retain the distance-aware checker.** It inspected 2,301,528 retained
edges across 248,476 probes with spans through four. Incorrectly using
one-step absence at longer spans would grant 8 / 109 / 7 actual conflicts.
Example: ordinary root 1, count 2,637, writer 3 of slot 65,186. The first
predecessor is unreachable in one step but **is** the third position on
a retained path. In the other direction, 18 / 266 / 15 of the full
grammar's grants faced a 4,096-bin veto without a corresponding full-key
conflict. No proposed grant conflicted. All parent D35 and D38 streams,
iterations and submissions reproduced.

**Revert the longer-path grammar as a default discovery step.** K2:1
alone modeled 0.7100 / 2.6625 / 0.4748% net. D and T raised the selected
second result by 0.0599 pp, short of 0.10 pp. The frozen full nominee
still passed its separate funding tests. No substitution.

## D42 · What happened after the first cutoff?

[Lock](pilot/wake.md) · [launcher correction](pilot/wake-launch.md) ·
[compact policy](wake.h) · [independent checker](wake_check.h) ·
[ownership](wake_tree.h) · [reader](wake_score.py) ·
[baseline](pilot/wake/baseline.json) · [sealed review](pilot/wake/seal.json) ·
[active builds](pilot/wake/active.json) · [result](pilot/wake/result.json).

**Park KD2:1.** D41 counted the work inside the subtrees that could
be skipped. The live search also changed later cutoffs, table contents
and move ordering. It needed more counts on all three blocks **before**
paying anything for the new check. On late turns, even the median root
got worse and the engine completed 23 fewer plies in total. No Mac build.

| Deepest iteration both finished | Ordinary | Late | Second |
|---|---:|---:|---:|
| Roots compared | 56 | 95 | 96 |
| G → KD2:1 counts | 3,779,336 → 3,815,401 | 5,518,114 → 6,060,952 | 4,242,483 → 4,405,733 |
| Gross saving % | −0.954 | −9.837 | −3.848 |
| Net saving %, pooled / median | −0.976 / +0.252 | −10.036 / −7.499 | −3.858 / +0.014 |
| Faster / tied / slower after fees | 32 / 0 / 24 | 43 / 0 / 52 | 51 / 1 / 44 |
| Pooled %, twice the fees | −0.998 | −10.234 | −3.868 |
| Different moves / scores there | 12 / 41 | 31 / 79 | 10 / 57 |
| Prior common depth, net % (roots) | −1.509 (56) | −6.061 (94) | −2.792 (95) |
| At original limit: deeper / equal / shallower | 13 / 32 / 11 | 18 / 47 / 31 | 14 / 59 / 23 |
| At limit: total ply change | +2 | −23 | −10 |
| At limit: different submissions / scores | 12 / 46 | 30 / 76 | 12 / 62 |

G reproduced all D41 offer identities, counts and prices. Its fresh
return fell on the **opposite** side of the null window from the
proposed score 394 / 2,726 / 444 times. Five interruptions excluded.
Those disagreements can occur in selective search even when the draw
dependencies are valid. The comparison above prices actual operations
up to each milestone, using G's mean clocks per count. No conversion
from depth to playing strength. Late 79 is the one-count forced reply
with no iteration and zero fees.

Two separately compiled active builds agreed on all iterations and
248 submissions. The audit compared both eligibility tests on 802,984
refused AB hits, checked identity on imports and writes, and visited
410,988 full-key descendants over the 11,463 / 61,157 / 6,895 grants.
There were 11,986 grants from earlier turns, 199,020 later stores with
grant ancestry, 70,348 imports of such entries and 3,321 regrants. The
4,096-bin test alone would reject 531 of the grants. No actual conflict
found. The host preflight covered 28 predicate and seven call-site cases.

**Keep the window disagreement count for choosing reviews.** With
14 / 24 / 24 slots fixed before activation, ranking roots by forecast
volume found 2 / 12 / 4 changed submissions; by disagreements, 4 / 11 / 6;
uniform expectation 3 / 7.5 / 3. The new rule cleared the second-block
requirement by exactly the required two changes and gained one on the
other blocks combined. It locates changes, not mistakes.

## D43 · Did G win more points?

[Lock](pilot/tempo.md) · [starts](pilot/tempo/panel.json) ·
[G turns](pilot/tempo/G.json.gz) · [R turns](pilot/tempo/R.json.gz) ·
[referee and scorer](tempo_score.py) · [result](pilot/tempo/result.json).
**Three more than SprintAD, with substantial uncertainty.** G finished
below 50% and the estimated increment was smaller than one SE (3.682 pp).
No direct increment test, extension, pooling with D29 or promotion.

| Against 3.2 | White W/D/L | Black W/D/L | Pairs at 0/½/1/1½/2 points | Score | Margin pp [paired 95%] |
|---|---|---|---|---|---|
| G, `d40-G` | 23/25/16 | 12/30/22 | 3/19/24/14/4 | 62½/128 | −1.17 [−7.31, +4.97] |
| R, SprintAD | 22/28/14 | 15/17/32 | 6/19/22/12/5 | 59½/128 | −3.52 [−10.27, +3.24] |
| G minus R | | | 21 better, 27 tied, 16 worse | +3/128 | +2.34 [−5.01, +9.70] |

Six-ply cluster bootstrap intervals in row order [−7.03, +4.69],
[−10.16, +3.13], [−4.69, +9.38]. **Keep matching openings and opponent.**
The variance of the difference relative to independent means was
0.650 [0.422, 0.917], replicating D29's precision result. Game
transitions, R rows → G columns in W/D/L order, White
`12,6,4 / 8,14,6 / 3,5,6`, Black `5,9,1 / 5,7,5 / 2,14,16`.

TWIC 1614 supplied 5,982 games. After excluding 15,538 prior symmetry
keys the shuffle skipped 1,103 overlaps and 35 short games. The 64
starts favor rarer openings. G / R rows ended with 73 / 83 mates,
47 / 35 repetitions, 3 / 5 insufficient material and 5 / 5 fifty-move
claims. No cap, flag or illegal move. Pessimistic margins unchanged.
Both rows passed independent refereeing and **all 37,060 stops** replayed
on the host. One look after both rows completed.

* G delivered 10,540,843 counts in 1,254,175 ticks on the 128 matched
  first decisions; R delivered 9,976,630 in 1,280,110. Rate gain +7.78%
  White, +7.90% Black. G searched more on 13, went deeper on 12 and
  changed three moves. All 1,163 common-history S turns agreed. Before
  the first stop change 754 matching decisions used 69,071,501 counts
  per disk and 8,159,285 vs 8,798,930 ticks (7.27% saved). All legs
  diverged, first at a stop on ply 11–55 (median 22), then in moves
  on ply 11–69 (median 27).
* G / R reached hard time on 828/8,964 and 925/9,563 turns; S did so
  on 992/8,966 and 956/9,567. Worst debit over hard by player G/S
  12/18 ticks, R/S 14/21, delivery at most five. Across both players
  minimum after debit **before** credit on moves 38–41: G row
  7,929 / 4,024 / 1,676 / 416,009; R row 7,124 / 4,288 / 1,783 / 414,027.
* Over all turns G/S completed 12.42/13.45 plies on average; R/S
  12.11/13.36. On absolute plies **40–120**, G/S delivered 547.94/496.53
  counts per nominal second but finished 12.68/13.42 plies. R/S delivered
  512.12/496.71 and finished 12.29/13.26. Positions and time differ;
  D45 controls both the history and the work limit.

## D44 · Does the gateway saving travel?

[Lock](pilot/echo.md) · [first W failure](pilot/echo/W-mame.json) ·
[diagnostic lock](pilot/echo-boot.md) · [passive W boot](pilot/echo/passive.json) ·
[live reader](echo_resume.py) · [accounting correction](pilot/echo-counts.md) ·
[observations](pilot/echo/) · [result](pilot/echo/result.json).
**Yes.** W is D40's same-wire control, without G's jump into quiescence.
Both disks passed all 299 strict and 21 MAME submissions with the full
TT and correct signed knight pointers. The eight additional MAME indices
include the 43-count mate. Compare only identical sets of positions.

| Elapsed search ticks W → G | Ordinary | Late | Second |
|---|---:|---:|---:|
| Strict Max Plus, 56 / 96 / 96 | 664,320 → 659,897 (0.666%) | 912,849 → 900,194 (1.386%) | 707,684 → 703,464 (0.596%) |
| Production, 7 / 6 / 8 | 80,413 → 79,760 (0.812%) | 67,380 → 66,694 (1.018%) | 53,062 → 52,787 (0.518%) |
| MAME, same 7 / 6 / 8 | 76,342 → 75,722 (0.812%) | 63,974 → 63,326 (1.013%) | 50,382 → 50,118 (0.524%) |

On the shared ordinary / late subsets MAME measured G savings of
1.256 / 1.695% against J and 7.265 / 6.608% against SprintAD. Across
all seven comparisons the largest absolute difference from corresponding
production savings was 0.01004 pp on MAME, 0.00051 pp on strict. Frames
and low-memory elapsed ticks agreed throughout. Total delivery W / G
6 / 25 ticks, including 14 on G's first command timed.

**Retain D30's multiplier for elapsed and incremental estimates.** With
factors 1 / 0.95 / 0.9493475605836601, summed absolute errors on elapsed
time were 20,234 / 230.40 / 41.78 ticks; on the W−G difference they were
84 / 16.90 / 16.55. All subsets passed their tests. The advantage over
0.95 is small for differences. No refit, match-clock or hardware inference.

**Keep the complete mailbox check.** At frame 2,640 the original reader
found version 1 in a copy of W disk sector 1,579 at RAM address 123,292.
The size field lay beyond the sector and read 1,795,169,343. The passive
scan found one initialized mailbox at 2,866,024 from frame 3,720, with
the expected 1,572,864 bytes and live bank. Only then did D44b issue
W's previously unstarted series. No measured search repeated. The first
offline charge check also stopped: the human ledger had carried D21's
different network count into four later entries. Recomputed each suite
from SprintAD and both strict logs and corrected the totals below.

## D45 · Which table reader cost depth?

[Lock](pilot/split.md) · [inputs](pilot/split/panel.json) ·
[host switches](split_data.py) · [design](pilot/split/design.json) ·
[sealed choices](pilot/split/seal.json) · [transfer](pilot/split/transfer.json) ·
[attribution](split_score.py) · [result](pilot/split/result.json).
**Study safe direct alpha-beta returns.** Archived 3.2 finished about
0.6 ply deeper than G on the *same* inputs at equal caps. Temporarily
ignoring history refusals at all three readers more than closed that
gap. This knowingly admits invalid scores. These host controls locate
lost depth; they cannot play, authorize a cutoff or estimate game points.

One randomly selected G decision per eligible D43 game at plies 40–120.
Game 9 leg 1 had no eligible turn. Each of 11 arms got its own 65,536-count
warm-up, followed the same two supplied moves, then had 102,400 counts.
All 127 histories and all submitted and completed moves passed legal
checks. One forced warm-up, one early target exit per arm. Across both
turns, the all-off and all-on switches reproduced every iteration and
submission of plain G and the separate `IGNORE_PATH` control respectively.
Average colors within opening first; 32 openings in each block.

| Target depth or change in plies | Design (63) | Transfer (64) |
|---|---:|---:|
| G, completed depth | 12.391 | 12.047 |
| S minus G | +0.594 | +0.578 |
| A: direct alpha-beta only | +0.469 | +0.328 |
| Q: direct quiescence only | +0.563 | +0.328 |
| E: estimate only | +0.047 | −0.063 |
| AQ / AE / QE | +0.719 / +0.750 / +0.297 | +0.438 / +0.422 / +0.406 |
| F: all three | +0.703 | +0.813 |
| A share [bootstrap 95%] | +0.435 [+0.201, +0.669] | +0.344 [+0.164, +0.529] |
| Q share | +0.255 [+0.062, +0.458] | +0.336 [+0.120, +0.583] |
| E share | +0.013 [−0.115, +0.143] | +0.133 [−0.031, +0.333] |

Shares average marginal effects over all six orders. A narrowly led Q
on transfer; the intervals do not separate them. A alone added 68,342 /
45,452 direct returns at targets, changing 14 / 18 moves. Q added 82,048 /
61,789 and changed 17 / 24. E changed 99,505 / 74,246 estimates, creating
10,899 / 6,723 immediate reverse-futility exits and removing 2,506 /
1,566. Large event counts did not imply a large depth gain. F changed
14 / 22 moves. See the records for all score and depth changes.

**Revert omission ranking.** The four-run isolated selector chose Q.
The four-run omission selector chose A: without it F lost 0.406 ply
on design. The two choices tied in isolated transfer gain, and A led
by only 0.0078125 ply of transfer attribution, short of 0.10. The
separate gate using all eight combinations funded A alone.

## D46 · Which predecessors matter?

[Lock](pilot/footprint.md) · [sample](pilot/footprint/panel.json) ·
[compact implementation](footprint.h) · [ownership](footprint_tree.h) ·
[independent checks](footprint_check.h) · [design](pilot/footprint/design.json) ·
[sealed picks](pilot/footprint/seal.json) · [build incident](pilot/footprint-build.md) ·
[build pairs](pilot/footprint/transfer-builds.json) · [transfer](pilot/footprint/transfer.json) ·
[reader](footprint_resume.py) · [result](pilot/footprint/result.json).

**P earned replication.** A table entry can fail G's history check
even on its original path. The proof says a searched position *might*
match an older one. The score writer already saw that older position.
If the same question has the same answer on the new path, the old
score can still travel. P uses the existing proof in reverse: at write
time remember only the past positions its retained continuations could
query. At read time compare the lists, including exact distances. A
different position can be ignored only if **both** keys miss. When
the proof can't exclude a distance, including on a required draw, keep
it. Reject overflow. No new traffic on the edges of the search tree.

Each plan uses the same 128 KiB, four 48-bit keys per record, with the
original TT identity assumption. An invalidation on any depth ≥2 score
write to a competing slot prevents stale ownership. A move-only update
doesn't take ownership. H compares all known predecessors, P filters;
B and J do the same respectively inside one search, omitting the shared
played prefix only when anchored. Require equal clocks and known lengths,
real endpoints and no EP. Only a denied non-PV alpha-beta return, stored
depth ≥2, can use the side table. Propagate the *original* proof.

TWIC 1615–16 supplied 12,841 games. After excluding 15,857 old symmetry
keys, skipped 3,734 openings and 266 short games to get 192 histories.
Each arm searched a warm-up at 65,536 counts and the position two
supplied plies later at 102,400. Compare work to the deepest iteration
both finished, charging observed operations at stipulated prices,
14,000 clocks/count. Each comparison can end at a different iteration.

| Target turns, design / transfer | H | P | B | J |
|---|---:|---:|---:|---:|
| Original-tree forecast, net % | 0.85 / 0.89 | 1.08 / 1.07 | 1.22 / 1.06 | 1.40 / 1.16 |
| Actual repeated search, estimated net % | 1.97 / 5.89 | **5.26 / 5.95** | 2.42 / 2.57 | 3.83 / 3.76 |
| Median net % | 1.79 / 5.44 | 6.72 / 3.40 | 3.38 / 1.60 | 4.78 / −0.38 |
| Total ply change at cap | −9 / +8 | −2 / +8 | −7 / +8 | +1 / +11 |
| Different moves at cap | 21 / 17 | 18 / 19 | 22 / 13 | 19 / 17 |
| Warm-up net %, separate | 1.38 / 0.76 | 2.18 / −0.15 | 2.77 / −0.17 | 3.09 / 1.42 |

P used 5,957,478 vs 6,310,868 counts on design, 6,037,839 vs 6,440,659
on transfer. Double cost still saved 4.93 / 5.64%. The preceding common
depth saved 3.66 / 2.91%. Faster on 54 / 53 targets, slower on 42 / 43.
Added 12,366 / 11,102 cutoffs on 94 / 93 targets, including 1,533 / 1,453
from a previous turn. H was within 0.056 pp of P on transfer. These are
host workload measurements; cold starts, late play and strength matter.

Across all four active policies and both turns, checked 1,717,749
denied probes, 118,123 grants, 13,404 differing prefixes and 67,381
retained descendants on those differences. No conflict. Tracked 163,228
later writes and 64,880 imports with grant ancestry, 7,639 regrants.
The independent compact builds and plain G matched their audited versions
on all 22,358 completed iterations and 1,920 submissions. The first
transfer launcher stopped before searching. D46b reproduced every
non-audit executable and verified that only six temporary path prefixes
and a GNU build ID changed between two fresh builds of each audit program.

**Revert both selection interventions.** The repeated-use selector
picked P instead of forecast J, a 2.194 pp improvement on transfer,
but finished three fewer total plies there. Both gained on G. In the
two anonymous menu orders every valid forecast choice was J, every
valid enriched choice P. The first two Jev calls and the first Gemini
Decision 2 call failed at transport (`ModelNotFoundError`); count G
as specified, no retries. Orders flipped for Jev in both menus and
Gemini in the enriched one, all due to errors. Mean regret in pp
fell 2.820 → 1.983 (uniform 2.316); Jev 4.072 → 2.975, Gemini
2.194 → 2.975, Astra 2.194 → 0. The no-regression rule failed.
This does not distinguish the models' judgment on successful requests.

## D47 · Did the gain survive cold and late starts?

[Lock](pilot/stride.md) · [runner and scorer](stride.py) ·
[G observer](pilot/stride/baseline.json) · [review seal](pilot/stride/seal.json) ·
[P pair](pilot/stride/active.json) · [result](pilot/stride/result.json).
**Not consistently. Park P before the Mac build.** The late workload
passed. Ordinary missed the 0.25% pooled floor and lost at twice the
price. The cold second workload failed on median and completed depth.
Even before considering strength, this isn't a reliable time saving.

| G → P, common completed depth | Ordinary | Late | Second |
|---|---:|---:|---:|
| G forecast: eligible / interrupted | 6,420 / 0 | 19,942 / 1 | 6,265 / 0 |
| Forecast net % | +0.627 | +0.832 | +0.705 |
| Actual counts | 3,654,904 → 3,641,077 | 5,856,767 → 5,658,740 | 4,198,737 → 4,123,668 |
| Gross %, before fees | +0.378 | +3.381 | +1.788 |
| Net %, pooled / median | +0.070 / +6.161 | +2.709 / +1.644 | +1.536 / −0.098 |
| Net %, double cost / G suite price | −0.237 / +0.076 | +2.037 / +2.638 | +1.284 / +1.538 |
| Faster / tied / slower | 32 / 0 / 24 | 49 / 0 / 46 | 45 / 0 / 51 |
| Different moves / scores | 15 / 43 | 24 / 73 | 18 / 63 |
| Prior common depth, net % (roots) | −1.833 (56) | −2.261 (94) | +1.041 (95) |
| At cap: deeper / same / shallower | 17 / 27 / 12 | 31 / 39 / 26 | 15 / 56 / 25 |
| At cap: total ply change | +3 | −1 | −15 |
| At cap: different moves / scores | 13 / 48 | 26 / 73 | 22 / 69 |

G reproduced the original lines and audit totals. P's independent
builds agreed on 2,855 iterations and 248 submissions. Late 79 still
used one count, no iteration or P operation. All 732,254 denied probes
agreed, with 26,987 grants (1,932 from earlier turns, 49 two turns
back). No conflict in 41,626 retained descendants on 8,108 unequal
prefixes. The audit followed 71,203 subsequent writes, 50,014 imports
and 1,684 regrants with grant ancestry.

**Weight behavioral reviews by root instability.** With 14 / 24 / 24
slots, ranking G's eligible subtrees by work found 5 / 10 / 5 changed
moves. D42's contradiction ranking found 5 / 8 / 7, missing its own
replication rule. Multiplying by the number of distinct moves in G's
last three iterations and submission found **6 / 11 / 10**. Uniform
expectation 3.25 / 6.5 / 5.5. Retain the weighting for choosing cases
to inspect. It detects differences; it doesn't tell which move is better.

## D48 · What can the caller tell apart?

[Lock](pilot/bargain.md) · [packets and replies](pilot/bargain/writers/) ·
[marks before traffic](pilot/bargain/marks.md) · [observer](bargain.h) ·
[observations](pilot/bargain/observed.json) · [result](pilot/bargain/result.json).
**Fund both implementations.** Static exchange evaluation asks whether
a move survives a material threshold after a sequence of recaptures.
Five search sites consume one bit. None needs the identity of the final
attacker. That gives two ways to avoid work:

* **F:** Keep the attacker scan and exchange in one frame. At either
  ordinary stop skip the last removal, log entry and undo. A king still
  has to come off, even on removal 18, because it could uncover a ray.
* **X:** With incoming result bit `res`, any verified nonking attacker
  worth `v ≤ swap − res` is enough. Every cheaper attacker also stops.
  The post-king scan only needs existence. Checked 200,010 arithmetic
  states against 600,030 alternatives, including 30 boundary neighbors.

| G host traffic | Ordinary | Late | Second |
|---|---:|---:|---:|
| Exchange calls | 3,382,345 | 4,156,686 | 3,562,709 |
| Needed a nonpawn list | 69.84% | 89.21% | 73.16% |
| Avoidable removals after the mover | 47.00% | 46.18% | 47.94% |
| List entries skipped by X over F | 2.19% | 1.45% | 3.03% |
| Witness actually costlier than minimum | 21,693 | 3,829 | 27,349 |
| Post-king scans | 125,528 | 641,114 | 193,816 |

Across **11,101,740 calls** F and X matched the original bit, required
attacker identities and full restoration. No live case reached removal
18. Keep castling and double-push cases. Capturing underpromotions from
the quiet generator don't qualify for quiet SEE. A first compiler check
rejected a product used as a Boolean; corrected before any search.

**Keep the backward question.** The parent asked for exact co-design.
The [intervention](pilot/bargain/writers/plus.txt) also asked what
differences the caller could observe. Sol went from neither stipulated
ingredient to both, Astra from the nonminimum stop alone to both:
**1/4 → 4/4**. All four proposed a shared frame. Credit for the two
ingredients is exposed rediscovery. A separate suggestion from Astra:
don't even test the king until the cheaper pieces fail. D49 tested its
value over the same operator design and selector.

## D49 · What did the one-bit answer save?

[Lock](pilot/balance.md) · [assembly](balance.S) · [independent oracle](balance_cases.py) ·
[linked and guest audit](pilot/balance/Y-audit.json) · [short ranks](pilot/balance/seal.json) ·
[full comparison](pilot/balance/nomination.json) · [handoff](pilot/balance/Y-handoff.json) ·
[decision](pilot/balance/result.json) · [rebuild](pilot/balance/rebuild.json).
**Adopt Y for exact development.** The simple fusion already paid for
most of the saving. The nine-search pick won all three full workloads.

| Design | SEE bytes | Nine ticks | Ordinary JIT | Late | Second |
|---|---:|---:|---:|---:|---:|
| G, previous disk | 676 | 15,867 | 659,896 | 900,197 | 703,463 |
| F, single frame and threshold | 394 | 15,352 | 633,753 | 870,216 | 675,801 |
| X, F + sufficient witness | 406 | 15,351 | 633,728 | 870,230 | 675,704 |
| D, F + deferred king | 406 | 15,329 | 632,749 | 868,632 | 674,649 |
| Y, both | 418 | **15,327** | **632,681** | **868,486** | **674,486** |

Sol suggested a two-byte piece/square undo token. Both prompted
authors expressed a stopping threshold `T = swap + (res XOR 1)`.
The additional algebra in the port: carry **only** `T`. Each subtraction
`T' = (1 + attacker value) − T` tests the stop (`≤0`) and prepares the
next scan. Store the incremented values directly. Recover the result
bit from the scan side and board side. Reserve 20,001 to ask whether
anything attacks after a king. A deferred king still requires checking
the actual square: the list can include an already removed piece.
Three other calls from evasion still need the 306-byte `find_lva`.

* Each disk retained G's host binary. Verified the six linked SEE
  calls, evasion routine, gateway, production vs diagnostic code modulo
  relocations, boot data, both update paths, and a patterned bank tail.
  Per arm, **60,750** interpreter exchanges matched both scalar C and
  independent geometry including guards, lists, board state and saved
  registers. The cases include both outcomes sensitive to removal 18,
  reversed equal-piece order, six author examples and 8,192 mixed cases.
  A standalone assembly preflight via stdin missed a relative include;
  testing the appended segment and all four complete builds succeeded.
* All four passed handoff and 299 JIT submissions. Only Y advanced.
  It saved **4.124 / 3.523 / 4.119%** over G, faster on 56 / 91 / 95
  roots, tied on the other six. Interpreter **632,680 / 868,487 /
  674,485** ticks, 4.124 / 3.522 / 4.119% saved; 299 matched. Full
  1,572,864-byte TT, 300,572 observed heap bytes free, 42,608 stack
  slack, 1,607 ticks to publication. A fresh build from D16 through
  G and Y reproduced the application, both labs and short checks.

**Keep deferral and testing a side proposal.** Marginal gains below
are percentage points of G time. The G/F/X selector chose X. Adding
D/Y picked Y and cleared the 0.10 pp second-workload gate. Picking
the smallest body F instead lost 0.187 pp there, uniform expected
loss 0.900 pp. The early witness stayed in the winning binary but
missed its standalone 0.05 pp gate. List traffic alone overstated
its value: the extra test has to be paid for too.

| Extra saving, pp of G | Ordinary | Late | Second |
|---|---:|---:|---:|
| X over F / Y over D | +0.004 / +0.010 | −0.002 / +0.016 | +0.014 / +0.023 |
| Early witness mean | +0.007 | +0.007 | +0.018 |
| D over F / Y over X | +0.152 / +0.159 | +0.176 / +0.194 | +0.164 / +0.173 |
| Deferred king mean | +0.155 | +0.185 | +0.168 |

## D50 · Why did cheaper common depths lose plies?

[Lock](pilot/stairs.md) · [reconstruction](stairs.py) · [seven panels](pilot/stairs.json).
**The common-depth test omits every extra iteration by construction.**
On D47 second, P saved 1.536% to the last common finish. Of 45 roots
with a saving, nine went deeper, 27 tied and **nine went shallower**.
The common levels gave P +0.0283 ply per turn over the top half of
the budget range. Levels only one search finished cost it 0.0737 ply.
The resulting **−0.0453** was negative even without pricing, and
P finished 15 total plies behind at the actual cap. Keep P parked.

Reconstructed 632 paired searches at 845,312 turn/cap combinations,
holding the state before each turn fixed. Two independent sums agreed.
Both work contributions use the **last** common G denominator. The sign
of the cumulative saving flipped on the final common iteration in
170/628 nontied comparisons. Deleting one ordinary root moved the
0.070% pooled saving anywhere from −0.995 to +1.163%.

| Panel | Prior + last step, pp | Top-half mean ply, raw / priced / double | Raw cap Δ plies | Review yield: last → area |
|---|---:|---:|---:|---:|
| D46 design warm | +0.955 +1.230 | +0.057 / +0.051 / +0.044 | +5 | 22 → 26 |
| D46 design target | +2.269 +2.994 | +0.103 / +0.097 / +0.090 | −2 | 18 → 26 |
| D46 transfer warm | +0.271 −0.421 | −0.015 / −0.021 / −0.026 | −7 | 23 → 23 |
| D46 transfer target | +1.780 +4.169 | +0.054 / +0.048 / +0.042 | +8 | 18 → 22 |
| D47 ordinary | −1.091 +1.161 | +0.024 / +0.018 / +0.012 | +3 | 10 → 17 |
| D47 late | −1.363 +4.072 | +0.015 / +0.003 / −0.009 | −1 | 23 → 42 |
| D47 second | +0.650 +0.886 | −0.041 / −0.045 / −0.050 | −15 | 15 → 20 |

**Retain area for another diagnostic rehearsal.** Using only the first
75% of each budget, rank by absolute signed area between the completion
curves over (50%,75%] instead of absolute work difference at the last
common finish. In the top quarter, that found **176 vs 129** absolute
plies of full-cap change. All three review gates passed, including
+5 on D47 second (uniform 11.25, oracle 29). This retrospective test
can prioritize inspection. It doesn't reconstruct a timed submission
or establish move quality.

## D51 · Did Y turn time into points?

[Lock](pilot/pace.md) · [openings](pilot/pace/panel.json) ·
[Y turns](pilot/pace/Y.json.gz) · [R turns](pilot/pace/R.json.gz) ·
[scorer](pace_score.py) · [result](pilot/pace/result.json).
**The speed gain was clear. The points gain is unresolved.** Y finished
below 50%. The increment was exactly one paired SE; the rule required
more. Close the screen. No pooling with earlier rows. Treat the single
R cap as an R win for the pessimistic increment: +4.69 pp.

| Against 3.2 | White W/D/L | Black W/D/L | Pairs at 0/½/1/1½/2 points | Points | Margin pp [paired 95%] |
|---|---|---|---|---|---|
| Y, `d49-Y` | 10/15/7 | 3/18/11 | 3/8/14/5/2 | 29½/64 | −3.91 [−13.10, +5.28] |
| R, SprintAD | 7/17/8 | 3/15/14 | 4/10/12/6/0 | 26/64 | −9.38 [−17.86, −0.89] |
| Y minus R | | | 14 better, 9 tied, 9 worse | +3½/64 | +5.47 [−5.68, +16.62] |

Six-ply cluster bootstrap intervals in row order [−12.50, +4.69],
[−17.19, −1.56], [−4.69, +16.41]. Paired variance ratio 0.795
[0.478, 1.210]: improved point estimate vs independent rows but missed
the replication gate. Keep matching for comparisons on identical
histories. W/D/L transitions R rows → Y columns: White
`2,4,1 / 5,8,4 / 3,3,2`, Black `2,1,0 / 1,12,2 / 0,5,9`.

TWIC 1617 supplied 4,565 games. The shuffle skipped 529 overlaps
and 13 short games after excluding 16,817 keys. The 32 starts favor
rarer openings. Y / R rows ended in 31 / 32 mates, 23 / 28 repetitions,
6 / 3 insufficient material, 4 / 0 fifty-move claims and 0 / 1 caps.
No flags or illegal moves. All **18,466** searches replayed exactly.

* The 64 first decisions used 5,789,062 counts in 658,811 ticks for
  Y, 5,412,656 in 689,158 for R. Rate gain 11.62% White, 12.15% Black.
  Y took more counts nine times, went deeper eight times and changed
  **no first move**. On 256 matching stops before any difference, both
  used 23,265,026 counts; Y used 11.04% fewer ticks. All 470 common
  S turns agreed.
* All 64 legs eventually diverged. First stop change on ply 11–38,
  median 19½; first submitted move change 13–48, median 23. On only
  **three** legs were these the same turn. Reviewing 16 legs by count
  gap or by depth gap first found one each (both White; uniform 0.75).
  Revert the depth-first change. D50 addressed a different outcome.
* Y/S hit hard time on 490/4,737 and 494/4,740 searches, R/S on
  443/4,488 and 371/4,501. Worst debit over hard 14/30 and 12/17 ticks,
  respectively; delivery at most five. Minimum after debit before credit
  on moves 38–41: Y row 8,332 / 4,852 / 2,761 / 414,062; R row
  12,958 / 6,539 / 2,683 / 413,986.
* On absolute plies 40–120, Y/S averaged 563.55/493.04 counts per
  nominal second and 12.59/13.27 completed plies. R/S averaged
  516.59/503.91 and 12.42/13.31. These are different positions.

## D52 · Can five event counts price the speedup?

[Lock](pilot/tariff.md) · [fit](tariff.py) · [sealed predictions](pilot/tariff/predictions.json) ·
[strict Max Plus](pilot/tariff/strict.json) · [MAME](pilot/tariff/mame.json) ·
[result](pilot/tariff/result.json). **Yes, for this rewrite.** Y beat G
again on every suite, with all 299 strict and 21 MAME submissions
matching. Largest discrepancy in relative saving: **0.00043 pp**
strict, **0.00492 pp** MAME, using the same cases on each side.

| Saving over G | Ordinary | Late | Second |
|---|---:|---:|---:|
| Strict, full | 4.1244% | 3.5222% | 4.1195% |
| Production, MAME indices | 3.9343% | 3.6570% | 3.6543% |
| MAME | 3.9328% | 3.6573% | 3.6494% |

Used the D44b locator and checked both live row bases, signed inverse,
bank bounds and TT. MAME used 72,744 / 61,010 / 48,289 internal ticks.
One individual second case was slower. Delivery added seven ticks over
21 submissions; no frame drift. D30's fixed multiplier beat 1 and .95
for each absolute timing set: across both engines, total absolute
error fell from 19,769 ticks unscaled or 221.40 at .95 to **47.08**.
For the **increment**, pooled absolute
error was 383 ticks unscaled, 13.80 at .95, 14.34 at the fitted factor.
It passed the comparison with unscaled, narrowly trailing .95.

**Keep event prices for another trial.** Fit through the origin on 56
ordinary JIT cases only. The five counts are calls, scans, nonpawn
scans, skipped removals and original list entries. Each contributes a
fitted incremental cost; these correlated terms aren't instruction
prices. The inputs and production results were already exposed. The
strict and external results below arrived after the predictions.

| Sum absolute error, ticks | G time | Calls | Five counts | Using measured JIT differences |
|---|---:|---:|---:|---:|
| Strict late, 96 | 6,431.66 | 2,322.71 | **251.82** | 10.00 |
| Strict second, 96 | 3,915.09 | 2,044.10 | **233.45** | 4.00 |
| MAME late, 6 | 312.90 | 137.80 | **8.37** | 3.01 |
| MAME second, 8 | 319.24 | 93.54 | **19.84** | 7.97 |

The five-count model reduced strict errors by 89.2% and 88.6% vs calls
alone. Signed errors (prediction minus observed) −45.35, −40.37,
+1.35, +14.11 ticks. Keep measuring final disks. The model still needs
the change implemented and priced somewhere.

## D53 · What changed the first different move?

[Lock](pilot/inherit.md) · [host snapshots](inherit.c) ·
[search lines](pilot/inherit/lines.gz) · [analysis](inherit_score.py) ·
[result](pilot/inherit/result.json).
**What the engines remembered mattered more than where the current
search stopped.** At the first disagreement on each D51 leg, swap the
two engines' persistent tables while holding the current stopping rule
fixed. That recovered both original moves in **48/64** cases at R's
stop and **46/64** at Y's. In 21 cases the stops were identical.

Replayed all 876 earlier decisions and the 128 submissions from the
played prefixes. Ran the eight combinations of three inputs on each
identical board. Both endpoints reproduced every completed iteration
and submission after clearing scratch and the evaluation cache. A stop
means a completed depth, or the exact work count for a hard stop.
Changing the tables can change the work required to reach that depth.

| Input switched R → Y | First / second half share | Pooled [95% opening bootstrap] | Move changes / 256 switches | Legs with negative share |
|---|---:|---:|---:|---:|
| T: transposition table | 48.70 / 45.31% | 47.01% [39.84, 54.04] | 161 | 1 |
| H: quiet and capture history, countermoves | 29.17 / 42.97% | 36.07% [29.95, 42.71] | 135 | 1 |
| S: current stop | 22.14 / 11.72% | 16.93% [10.68, 23.44] | 65 | 3 |

Shares measure **move identity**, counting R's choice as 0, Y's as 1,
any third move as ½, averaging each marginal over all six switch orders.
Third moves occurred in 72 cells on 30 legs. This sample conditions on
disagreement; the shares say nothing about which move was better or how
many points a change gained. T and H both qualified; study T first.

**Require complete histories for attribution.** Starting cold on the
right board recovered 49/128 moves but just one complete pair. Warming
up on only the previous turn cost 32.7% of a full replay, recovered
52 moves and six pairs. The pair gain was +4 then +1, short of +4 on
each half. It predicted disagreement 31 times but **25 of those did
not reproduce both moves**. A different answer alone is a poor test of
whether a reproduction captured the mechanism.

## D54 · Which part of the table mattered?

[Lock](pilot/relay.md) · [observer](relay.h) · [collection](pilot/relay/collect.json)
· [sparse inputs](pilot/relay/pack.gz) · [replay](pilot/relay/replay.json)
· [single-table control](pilot/relay/plain.json) · [analysis](relay_score.py)
· [result](pilot/relay/result.json).
**Keep both readers.** A stored move can guide the search even when
its score cannot be trusted. To separate those effects, take the move
from one table and the score, depth, bound type and proof from the
other. Apply each new write independently to both. Keep all checks on
score use. Split T in both orders inside each of D53's six switch
orders; M+B exactly recovered T on every leg.

| Reader | Fraction of T, first / second half | Pooled share of total [95%] | Move changes / 512 switches |
|---|---:|---:|---:|
| M: suggested move | 36.90 / 47.99% | 19.86% [15.10, 24.74] | 256 |
| B: score record | 63.10 / 52.01% | 27.15% [20.90, 33.98] | 304 |

B changed more moves on both halves, but missed 60% on the second.
M−B was −7.29 pp [−16.41, +1.56] resampling whole openings. These
are still changes in move identity, conditional on disagreement.

**Retain sparse replay for exact regression.** Run an initially empty
table on the same writes. Wherever its raw reply differs from a warmed
table's, save the latter's **initial** bucket, both ways in order.
Recording only hits on old entries would miss 6,307 needed buckets
across the 128 snapshots, at least one in each. A current write can
inherit a move or choose a different victim. The cold table reveals
these effects even when the read sees only a current entry.

* Saved 679,637 buckets. Including all history arrays, 23,962,658
  bytes before compression (13,164,552 after), versus 207,618,688
  dense and 218,368,116 indexing every probed bucket. The two halves
  used 11.53 / 11.55% of dense, 11.09 / 10.86% of all-probed.
* All 1,024 searches matched the chronological fingerprints of
  95,495,248 probes and 23,293,051 writes, every completed iteration,
  submission, hint and count. The original single-table code also
  matched all 128 endpoints at 13.91% of the chronological work.
  This saving applies to **repeats**. Building the fixture included
  the complete warm-up. Any new tree needs its own history.

## D55 · Which table states can never occur?

[Lock](pilot/stamp.md) · [prompts and responses](pilot/stamp/writers/)
· [grading](pilot/stamp/marks.md) · [proof](stamp_proof.py)
· [observer](stamp.h) · [failure](pilot/stamp/failure.json)
· [restart rule](pilot/stamp-resume.md) · [corrected run](pilot/stamp/observed.json)
· [result](pilot/stamp/result.json).

**Fund a 68000 writer and measure the occupancy shortcut separately.**
Starting from a clear table, a write fills the first vacancy, replaces
a live entry or updates its move. It never leaves the second way live
and the first vacant. A live tag cannot be zero, even at age wrap.
This licenses a whole-byte vacancy test. A zero key can also match an
empty entry on **write**: it selects the right vacancy, inherits a zero
move and cannot protect depth zero. A probe still needs validity.

Closing the abstract states under writes gave ten key shapes and
12,270 transitions, including 170 false hits on vacant keys. A hole
in front of a live zero key breaks the proof. Checked 12,288 age and
flag cases, 12,675 depth tests and 131,072 signed score conversions.
A second writer agreed with Y on **both raw ways** after all 26,204,558
requests in the accepted runs. D39 counted only full overwrites;
its totals match exactly after removing 148,106 protected requests
from the three timing workloads.

| Workload | Writer calls | Calls/count | First way vacant or key hit |
|---|---:|---:|---:|
| Ordinary | 1,142,758 | 0.1993 | 87.76% |
| Late | 2,013,719 | 0.2288 | 88.32% |
| Second | 1,188,741 | 0.1929 | 95.21% |

**Use complete histories to estimate write costs.** On the same 128
decisions, sparse replay reproduced the requests, probe replies, hints,
iterations and outcomes. It changed the destination of **949,644 of
2,688,806 writes** (35.49 / 35.17% by half), even though no protection
decision or inherited move changed. The fraction seeing two live ways
fell from 51.17% to 16.02%. D54 still provides a fast regression fixture.

The initial D55 loader reused a destination containing 2,255 extra
buckets. `f8g8` survived while −216 became −209. Clearing and checking
the destination before every load fixed it; the six repeated chronological
searches also matched their earlier case digests. Both runs are charged.

**Drop the extra induction question.** D48's backward prompt alone
earned 3/4 marks. Adding forward reasoning earned 3/4 again: Sol
gained one, Astra lost one. The proof was useful, but asking for it
didn't reliably elicit both shortcuts. Carry two separate suggestions
into D56: compare the packed depth and tag, and save the bucket address
and key across recursion.

## D56 · Can the caller's stack supply the table entry?

[Lock](pilot/imprint.md) · [generator](imprint_build.py) · [68000 writer](imprint.S)
· [independent cases](imprint_cases.py) · [link and guest checks](imprint_check.py)
· [short seal](pilot/imprint/seal.json) · [full field](pilot/imprint/nomination.json)
· [decision](pilot/imprint/result.json) · [rebuild](pilot/imprint/rebuild.json).
**Adopt P for exact development.** Repacking the arguments saved most
of the time. The shortest writer, A, was the slowest of the four new
disks once the caller had to keep two more values live across recursion.

| Design | Writer bytes | Nine ticks | Ordinary JIT | Late | Second |
|---|---:|---:|---:|---:|---:|
| Y, previous disk | 574 | 15,327 | 632,681 | 868,486 | 674,486 |
| C, common port | 328 | 15,262 | 630,106 | 864,011 | 671,816 |
| V, C + occupancy shortcut | 300 | 15,253 | 629,813 | 863,518 | 671,485 |
| P, V + packed comparison and key omission | 298 | **15,251** | **629,765** | **863,397** | **671,444** |
| A, P + address and key carry | 274 | 15,302 | 631,837 | 866,224 | 673,671 |

* C uses big-endian `move:score` as one long, adjusting just the low
  word on mate. The caller packs `depth:flag` into a word; the age
  producer advances by four once per turn. The writer ORs it into
  the low byte. Quiescence can push a constant. This takes 12 argument
  bytes instead of 18, with no local frame or saved registers. V uses
  the D55 prefix invariant to test key before vacancy on each way.
* On a hit P avoids rewriting the key. For an entry of the same age,
  clear the resident tag byte and subtract 512 for an incoming non-exact
  bound. Compare **signed** with the incoming depth and tag word. The
  adjusted resident can go negative; the low byte of the incoming word
  cannot reach the next depth. Exhausted 36,864 age and 811,200 protection
  comparisons. See [which ideas came from the authors](pilot/stamp/marks.md).
* C−Y, V−C, P−V and A−P saved **0.39586, 0.04907, 0.00608 and
  −0.33018 pp** of Y respectively on the second workload. Retain the
  common port and occupancy shortcut as reusable techniques. The
  two-tick short lead over V was real here, but too small to justify
  routinely expanding the field with both extra proposals. Second
  regret: P 0, control V 0.00608, uniform 0.16848 pp. A grew the
  linked alpha-beta and quiescence bodies by 42 and 58 bytes, and
  consumed another 208 bytes of observed stack.

P saved **0.46090 / 0.58596 / 0.45101%** over Y. The interpreter
gave 629,765 / 863,398 / 671,444 ticks, saving 0.46074 / 0.58596 /
0.45086%. On both cores P was faster on 56 / 92 / 95 positions and
tied on the rest. The three interruption sets used 118 / 1,275 /
21,655 ticks. All four full handoffs and all 299 JIT submissions per
arm passed; P also passed all 299 interpreter submissions.

The first link reader compared four bytes of a relocated load in the
**next** block. [Recorded the stop](pilot/imprint-reader.md) before
boot, checked the target against `g_ctx+36`, normalized just the
address and reused the same C diagnostic. Verified all seven new call
sites per arm, 25,600 guest writes each against independent bytes and
Y's host C, and all 1,572,864 live table bytes after each short search.
The [P audit](pilot/imprint/P-audit.json) and [handoff](pilot/imprint/P-handoff.json)
show 1,607 ticks to table publication, 300,828 observed heap bytes free
and 42,608 stack slack. Rebuilding the entire chain reproduced the
production and both diagnostic applications, code checks, tables and
short timings. This is a speed result; D51 tested Y.

## D57 · Does the writer still pay on complete histories?

[Lock](pilot/postage.md) · [frozen predictions and stops](pilot/postage/predictions.json)
· [strict](pilot/postage/strict.json) · [MAME](pilot/postage/mame.json)
· [Y histories](pilot/postage/Y.json) · [P histories](pilot/postage/P.json)
· [scorer](postage_score.py) · [result](pilot/postage/result.json).
**Yes.** Replayed every earlier decision up to the first move disagreement
in D51, using both players' actual stops on **both** disks. The legal
prefixes, move, score, completed depth and counts matched throughout.
P was faster in 876/876 earlier and 128/128 target searches, saving
41,487 of 9,787,085 ticks (0.42390%) and 6,689 of 1,587,277 (0.42141%).
By half, targets saved 0.4153 / 0.4241% using R stops and 0.4130 /
0.4315% using Y stops. This replays the decisions at fixed work;
neither disk was deciding when to stop.

| P saving over Y | Ordinary | Late | Second |
|---|---:|---:|---:|
| Strict, full | 0.46074% | 0.58596% | 0.45086% |
| Production, MAME indices | 0.50247% | 0.56338% | 0.46404% |
| MAME | 0.50313% | 0.56220% | 0.46802% |

All 299 strict and 21 MAME submissions matched. Largest deviations
from the corresponding production savings were 0.00016 and 0.00398 pp.
P's linked bank pointer moved 12 bytes relative to the mailbox. Checked
the live inverse witnesses on both emulators. MAME used 72,378 /
60,667 / 48,063 ticks; ten delivery ticks total, no frame drift.

**Prefer calls alone for this writer.** D52's five-price success on
exchange evaluation didn't carry over. Fit the same 56 ordinary cases
only; three counts are writes, key matches and protected requests.
Five adds empty-first and both-live writes.

| Sum absolute error, ticks | Y time | Calls | Three | Five | Measured JIT differences |
|---|---:|---:|---:|---:|---:|
| Strict late, 96 | 1,133.40 | 77.92 | 72.17 | 62.41 | 4.00 |
| Strict second, 96 | 367.41 | 38.28 | 35.80 | 35.56 | 3.00 |
| MAME late, 6 | 63.98 | 5.85 | 6.39 | 5.65 | 3.53 |
| MAME second, 8 | 32.36 | 6.49 | 6.39 | 5.94 | 6.38 |

Five beat calls by 19.9% and 7.1% on strict, short of 25% on each.
On the chronological targets its error actually **increased**.

| Target error, absolute (signed) | First 64 | Second 64 |
|---|---:|---:|
| Calls | 74.01 (+70.97) | 102.57 (+101.17) |
| Three, dense | 70.15 (+68.71) | 91.54 (+90.47) |
| Three, sparse | 70.15 (+68.70) | 91.54 (+90.47) |
| Five, dense | 151.87 (−147.85) | 188.25 (−183.56) |
| Five, sparse | 31.33 (+3.01) | 36.52 (+21.18) |

**Reject the three-price sparse shortcut.** It gained only 5.2 / 10.8%
over calls. A match disappeared at zero-based endpoint 27 and appeared
at 81, even though pooled matches were exactly equal. Both searches
still returned the same answer. Five with *wrong* occupancy predicted
better here: reducing occupancy offset a large underestimate from the
fit on much emptier tables. That comparison was diagnostic. Keep
complete histories for physical costs.

## D58 · What did the full table throw away?

[Lock](pilot/spill.md) · [observer](spill.h) · [driver](spill.py)
· [design](pilot/spill/design.json) · [empty-option correction](pilot/spill-pass.md)
· [selection](pilot/spill/seal.json) · [transfer](pilot/spill/transfer.json)
· [scorer](spill_score.py) · [result](pilot/spill/result.json).
**Park the overflow table.** In D51's played middlegames a different
key evicted another position 31.6 million times. Even a free host
archive of the last displaced entry for every key fell short of the
1% work gate on every opening. This measures two uses on the original
tree: a direct return and moving a later successful reply to the front.

Replayed all 64 Y legs through absolute ply 120 or game end on P.
All 3,261 submissions matched, including 16 forced moves. On the 502
turns shared with D55 the iteration lines, probes, hits, writes,
protected requests and two-live counts matched too. A primary hit
always wins. Displaced scores still need their own history evidence,
checked with the 4,096-bin shadow. The search never saw a new reply.

| Plies 40–120, 16 openings per block | Design | Transfer |
|---|---:|---:|
| Both ways live on write | 98.04% | 98.15% |
| Different-key evictions | 15,778,749 | 15,839,697 |
| Archive hits in eligible misses | 696,345 | 605,263 |
| Possible direct cutoffs / late cutters | 362,663 / 9,237 | 306,775 / 8,162 |
| Zero-length / interrupted intervals | 178,598 / 1 | 147,128 / 2 |
| Raw / distinct covered counts | 773,808 / 716,567 | 687,949 / 637,785 |
| Distinct as % of work | 0.5820% | 0.5363% |
| From earlier turns only | 0.5529% | 0.5095% |
| Alpha-beta / quiescence | 0.5385 / 0.0493% | 0.4977 / 0.0447% |
| Per-opening range | 0.341–0.939% | 0.361–0.774% |

Intervals can overlap. A hint gets only the work on earlier children,
and only when the stored move actually cut after them. On plies 11–39
the full archive covered just 0.184 / 0.193%.

**Retain costed selection for another rehearsal.** Four ways to fill
8,192 spare records × three reading rules, plus PASS. Ranking by event
count chose B0T: index by bucket, copy every eviction and look on all
eligible misses. On transfer it paid for 70,826,731 lookups, hit
243,281 times and covered 0.236% of work before fees, **−0.383%**
after. The best non-pass B2D still lost 0.149%. Pricing the full bill
chose PASS, best again on transfer, also 0.454 pp ahead on the early
turns. Uniform mean middlegame regret 0.281 pp. These are stipulated
costs, not measured timings. The first scoring run omitted PASS's
explicit zero event count; corrected that before selection or transfer.

## D59 · Did the unfinished iteration pay next turn?

[Lock](pilot/dividend.md) · [forks](dividend.c) · [collector](dividend.py)
· [capture](pilot/dividend/capture.json) · [traces](pilot/dividend/lines.gz)
· [scorer](dividend_score.py) · [result](pilot/dividend/result.json).
**Require two-turn checks. Fund a prediction test.** Over all 3,261
searches, 361 hit the hard stop. Work since the last finished iteration
totaled 30,773,812 counts, 9.06% of all work. Six had no successor
in the panel. On 33 of the other 355 the interrupted iteration actually
changed the submitted move. That leaves 322 where stopping at the last
finish would have sent the **same move**.

Replay both full F and early E on each such turn. Play the real move
and opponent's reply. Give the next search the same count budget B in
both cases, up to the actual hard stop or the first poll **after** the
actual finish. Mix the transposition table T and ordering histories H
in both orders. Also run E with every whole poll of the saved work
added to B. Check real submissions including salvage. P reproduced
all D58 traces. Carried the independent dependency records with their
table; 83,755,892 accepted of 101,215,993 checked probes.

| When the original move survived | Design | Transfer | Pooled [95%, resample openings] |
|---|---:|---:|---:|
| Turns / counts withheld, % of all work | 141 / 6.90% | 181 / 9.26% | 322 / 8.07% |
| Successor moves changed, F vs E | 38 | 62 | 100, 31.06% [26.15, 35.38] |
| F−E ply at B | +0.426 | +0.392 | +0.407 [+0.259, +0.563] |
| F−E mean ply across upper half of polls | −0.073 | −0.043 | −0.056 [−0.169, +0.054] |
| T contribution to mean | +0.083 | +0.062 | +0.072 [−0.018, +0.160] |
| H contribution to mean | −0.156 | −0.105 | −0.127 [−0.183, −0.075] |
| Extended E−F ply at cap | +0.688 | +0.646 | +0.665 [+0.553, +0.774] |
| Extended E−F mean ply across polls | +1.406 | +1.294 | +1.343 [+1.215, +1.474] |

B often sits just beyond a finish **selected by F itself**. That
favors F at the endpoint; its extra depth didn't persist across budgets.
See [D61](#d61--which-search-chose-the-budget) before interpreting
even the mean: using an external cap reversed its sign.
The area comparison weights each successor equally, shifting each E
poll by the same credit. Of 27,390,805 counts withheld, 27,381,056
fit whole polls and 27,066,102 were used. Extended E changed 108/322
successor submissions relative to F. Among 255 sources from ply 40
on, F vs E changed 80 moves; extending E gained 163 total plies. In
the 33 separate salvage rejoins, forcing the original continuation
gave 10 next-move changes at equal counts, 12 with credit.

**Keep the cheap probe survey for review.** Before searching the
successor, compare the two tables' raw replies at its root and every
legal child. Weight each difference by the square of one plus the
greater stored depth. The 18,956 primary probes found 3,845 differences.
In the top quarter this found **14 vs 7**, then **16 vs 13** move
changes compared with ranking by work withheld (uniform 9.43 / 15.41,
oracle 35 / 45). It uses the actual reply, unavailable at the earlier
stopping point. These are isolated forks with hindsight, not time
actually recovered, a measure of move quality or a new clock policy.

## D60 · Can the engine spot the last useful finish?

[Lock](pilot/forecast.md) · [features and solver](forecast.py) ·
[author plan](pilot/forecast/writers.plan) · [prices](pilot/forecast/F.txt)
· [with examples](pilot/forecast/plus.txt) · [selection](pilot/forecast/seal.json)
· [scoring](forecast_score.py) · [result](pilot/forecast/result.json).
**Park early stopping. Revert the example pairs.** A decision to skip
the next level has to come before we know how it ends. We could have
reached all 141 / 181 of D59's useful stopping points. The selected
rule found 54 / 61. It also gave up completed work and sometimes
submitted a different move. No transfer nominee cleared every gate.

At every non-mate finish from depth five where the engine chose to
continue, use only the prefix so far, the hard limit and the previous
turn's work rate. Verified the inputs twice on 12,499 / 12,072 such
prefixes in 1,633 / 1,590 searches. Count just the first alarm per
search. For a hit, credit the work that the interrupted level would
have spent. Otherwise charge all work up to the last completed level.
Also charge D26's 409,600 counts per immediate change of move. Net
is a percentage of **all** work. A move change isn't a known mistake.

| Best per source | Design net | Transfer hits / alarms | Move changes | Transfer credit | Net / double change price |
|---|---:|---:|---:|---:|---:|
| H, cumulative work | +0.358% | 38/41 | 1 | 0.433% | +0.189 / −0.055% |
| G, ten hand formulas | +0.559% | 31/42 | 2 | 0.544% | −0.122 / −0.610% |
| Sol | +0.591% | 33/45 | 3 | 0.634% | −0.306 / −1.037% |
| Astra | +0.449% | 38/43 | 1 | 0.456% | +0.175 / −0.069% |
| **Sol + pairs** | **+0.637%** | **61/81** | **5** | **1.161%** | **−0.316 / −1.536%** |
| Astra + pairs | +0.481% | 38/50 | 2 | 0.699% | +0.031 / −0.457% |

All eight OpenAI expressions parsed. Each competed with G after the
same filter and threshold search. Rank by design net less the best
positive opening. [Sol](pilot/forecast/Splus.json) won with
`6u + 2x + 12s − |g| − |h| ≥ 1295`: work in 256ths of the hard limit
at the previous rate (u) and at nine counts/tick (x), a streak of
unchanged moves (s), and the last two clipped score changes (g, h).
On transfer: 1,949,272 credited − 432,029 forgone − 2,048,000 for
changed moves = **−530,757**. Three changes missed a salvage and two
preceded a further finish. Only the net gate failed. Regret vs H
0.505 pp, uniform 0.239 pp including PASS. Each author received the
same eight pairs of near misses in the extra condition. Sol lost
0.010 pp with two more move changes, Astra 0.144 pp with one more.

On its true hits only, the winner's early exit changed the next move
15 / 20 times at equal counts and 16 / 17 with credit. Reinvesting the
work gained 0.770 / 0.798 ply across the upper polls and 9 / 10 total
plies at the cap. No repeated-policy test earned funding.

## D61 · Which search chose the budget?

[Lock](pilot/residue.md) · [history switches](residue.h) ·
[driver](residue.py) · [capture](pilot/residue/capture.json) ·
[traces](pilot/residue/lines.gz) · [analysis](residue_score.py) ·
[result](pilot/residue/result.json).
**Use a budget defined before either search. Keep quiet history.**
D59 compared the next searches at a budget set by one of them.
We replayed exactly the same histories, this time giving every next
search 102,400 counts. F keeps the state left by the unfinished
iteration; E has only the last completed state. Always play the two
actual moves. On the 322 sources where the early move was the same,
F changed 97 next submissions and gained **0.196 ply** at the cap.

| Full minus early, 322 cases | At the chosen poll | Mean over its upper half |
|---|---:|---:|
| D59, actual F stop or poll just after finish | +0.407 | −0.056 |
| Fixed 102,400, neither side chooses | +0.196 | +0.178 |
| Poll after F's last finish through 102,400 | +0.829 | +0.085 |
| Poll after E's last finish through 102,400 | −0.540 | +0.224 |

The bottom three rows use **identical searches**. Changing only where
we read the curves can make either side look deeper. At F's last
finish F keeps its entire depth while E can only lose levels; reverse
that logic at E's finish. Averaging reduces that swing, but D59's
averages missed the fixed-budget estimates. For total, table and
ordering effects together, absolute error from the old endpoint vs
old average was 0.567 vs 0.430 ply on design and 0.371 vs 0.499 on
transfer. Reductions +24.3% / −34.6% failed the 25% gate. No component
was within 0.05 on both halves. Retain D50's use for review only.
D59's frozen table-probe ranking found 13 vs 10, then 17 vs 14
changed moves compared with ranking by work withheld.

Among the 255 same-move sources from ply 40 on, the mean gain was
+0.157 / +0.219 ply by half, with 33 / 46 changed next moves. On the
13 / 20 salvage cases, F gained +0.093 / +0.808 and changed 4 / 7.
These last cases force the actual first move even when E would have
played something else. Including them gives +0.211 ply across all 355
cases, with 108 changed next moves.

| Mean ply over the upper 800 polls | Design | Transfer | Pooled [95%, resample openings] |
|---|---:|---:|---:|
| F−E, same source move | +0.142 | +0.207 | +0.178 [+0.055, +0.298] |
| T, table contribution | +0.208 | +0.204 | +0.206 [+0.115, +0.294] |
| H, ordering contribution | −0.066 | +0.003 | −0.027 [−0.089, +0.038] |
| Restore quiet history only, all 355 | −0.033 | −0.054 | −0.045 [−0.115, +0.028] |

**Reject the quiet-history rollback even with a free snapshot.** At
full T, cross the quiet scores, capture scores and countermoves. Over
all 355 cases, including 33 salvage rejoins, the three contributions
from the interrupted level averaged −0.007, +0.009 and −0.031 ply
over all six switch orders. Restoring each array **alone** instead
cost 0.045, 0.028 and 0.029 ply respectively, and changed 111, 37 and
100 submissions. Restoring all three together gained 0.029 ply and
changed 96. Marginal effects depend on the other arrays. Restoring
quiet scores alone lost 11 / 13 total plies at the cap. Their normal
decay on entry still left 132,867 of 133,349 differing cells unequal.

All 3,261 chronological and 355 early lines matched D59. The ten
successor runs per case reproduced every overlapping completed prefix
and the two forced moves. Checked 127,220,761 probes against the
independent shadow; 105,839,940 accepted. The fixed cap measures depth
on the next turn, without pricing the work on the source turn. It
doesn't resolve whether that work improved any particular move.

## D62 · Can counting do its own scheduling?

[Lock](pilot/dial.md) · [packet](pilot/dial/F.txt) · [extra question](pilot/dial/plus.txt)
· [requests](pilot/dial/calls.json) · [grading](pilot/dial/marks.md)
· [entry invariant](pilot/dial/entry.md) · [enumerator](dial.py) · [result](pilot/dial/result.json).

**Test a byte counter on the Mac. Drop the extra question.** Checking
the clock costs time even when the engine can keep searching. Only one
entry in 64 can set the stop flag. In P an interrupted child unwinds
all the way to the root before another entry can start. This lets a
non-poll entry skip the flag read. Keep every check after returning
from a child, including those before a repeat search.

There are two ways to make the same instruction count work and decide
whether to poll. Count down from 64, or start a byte at zero and add
four. Both hit zero at the right instant; the second starts the next
cycle automatically. On a poll, add 64 to an unsigned 32-bit base before
checking the limit, time and possible abort. Readers between polls add
the partial block to the base. D39–40 recorded 20,695,975 charges at
these sites, one forced result outside them and 20,372,607 non-polls.

* Of 114,688 step, start, branch and reset choices, 108 worked with
  reload and 25 without. Both representatives passed 36,864 boundary
  checks each, including wrap through zero and competing stop reasons.
* Both Sol and Astra independently proposed adding four and branching
  on zero or carry, with and without the extra machine-flags question.
  **4/4 marks both ways.** Sol also suggested counting completed blocks
  in units of 64 instead of nodes. That alternative remains untested.
  The operator had already specified both fast paths. This tests
  rediscovery on a supplied problem, not who would have found it first.

## D63 · Did the clever counter win?

[Lock](pilot/pulse.md) · [counter](pulse.h) · [builder](pulse_build.py)
· [compiler preflight](pilot/pulse-asm.md) · [host checks](pilot/pulse/D-trace.json)
· [linked checks](pulse_link.py) · [live checks](pilot/pulse/D-audit.json)
· [short seal](pilot/pulse/seal.json) · [long comparison](pilot/pulse/nomination.json).

**The ordinary countdown won all three workloads.** Both D and Z use
one byte update and one branch between polls. Z avoids D's reload on
the 64th charge, but lost 0.192 / 0.236 / 0.202 percentage points of P
on the whole search. The compiler also changed surrounding code: for
example, the alpha-beta frame grew from 484 bytes in D to 488 in Z.
These results cannot identify the reload's isolated cost. Keep the
short whole-engine comparison. The short winner's second-workload
regret was zero, versus 0.28202 pp for uniform choice.

| Design | Nine ticks | Ordinary JIT | Late | Second |
|---|---:|---:|---:|---:|
| P, previous disk | 15,251 | 629,765 | 863,397 | 671,444 |
| G, stop test only on polls | 15,211 | 628,351 | 861,883 | 669,851 |
| B, self-wrapping byte | 15,180 | 626,979 | 859,358 | 668,444 |
| D, countdown + G | **15,152** | **625,832** | **857,291** | **667,208** |
| Z, B + G | 15,177 | 627,038 | 859,328 | 668,561 |

| Savings in pp of P: ordinary / late / second | Alone | Added to the other change | Mean |
|---|---:|---:|---:|
| Gate the entry stop test | +0.225 / +0.175 / +0.237 | −0.009 / +0.003 / −0.017 | +0.108 / +0.089 / +0.110 |
| Split off a self-wrapping byte | +0.442 / +0.468 / +0.447 | +0.208 / +0.296 / +0.192 | +0.325 / +0.382 / +0.319 |

Both techniques cleared the mean threshold, but their effects were
not additive. Z missed its 0.45% prediction on ordinary and second.
D saved **0.62452 / 0.70721 / 0.63088%** over P. It was faster on
56 / 90 / 95 positions and tied on the rest. All four disks passed
handoff and matched all 299 JIT submissions.

* The target compiler rejected `asm goto` with an output in an isolated
  preflight. Switched to an explicit symbol and memory clobber before
  the first build. Checked the resulting instructions, all four linked
  poll paths (one source path is duplicated), D40 gateway, exchange
  and writer. The regular host binary stayed identical.
* Each host twin reproduced all D40 streams, including 43 stops on the
  first fused charge and 48 on the second. Passed 14 entry cases and
  16,384 count and callback tests. All 48 iteration reports were between
  polls. On the actual guest, depth four ended at 701: D held 640 and
  a countdown of 3, with 231 counts for the best move. Limits 65 and
  513 stopped at 128 and 576. All nine live table images matched P.
* [D handoff](pilot/pulse/D-handoff.json): 4,608 installed bytes free,
  300,296 observed heap bytes free, 42,592 stack slack, 1,607 ticks to
  table publication. Both neural paths and the 128 KiB canary passed.
* [Interpreter](pilot/pulse/D-interp.json): all 299 matched. The main
  workloads cost 625,833 / 857,291 / 667,209 ticks, saving 0.62436 /
  0.70732 / 0.63073% over P. All three totals were within one tick of JIT.
* [Fresh-root rebuild](pilot/pulse/rebuild.json): reproduced all eight
  production applications, links, D63 streams, live tables and short
  timings. The [report writer](pilot/pulse-report.md) initially expected
  the old D32 build-record hash despite the new HFS timestamps and elapsed
  time. Reconciled all 17 records byte for byte using the actual new
  times and image hashes, without rerunning searches. [Accept D](pilot/pulse/result.json)
  as the exact development reference. D51's playing decision stands.

## Cost ledger

[`ledger.py`](ledger.py) independently counts raw attempts, checks
this table and matches the [evidence hashes](reproduce.md) to files.
Its first check expected a digit where the prose spelled out the error
count. Standardized the prose to digits; the totals agreed.
`audit.py` reconstructs 253 requests including three failed transports.
`recovery_route.py`, `reply_score.py`, `parcel_route.py` and
`footprint_route.py` verify D25, D27, D39 and D46's separate 12-request
plans and seals. `forecast_write.py` and `dial_write.py` check D60 and
D62's four author requests each.
Total: 309 attempts including 6 errors, 1,109,853 serialized input
bytes, 4,773.763 summed seconds.
Summed request seconds include concurrent calls, not operator
time or wall time. Smoke tests are outside the trials.

| Through D63 | Attempts (errors) | Serialized input bytes | Seconds | Reported USD |
|---|---:|---:|---:|---:|
| Jev 1.13 Free | 82 (2) | 125,159 | 38.484 | 0 |
| Gemini Decision 2 | 82 (1) | 125,708 | 53.667 | 0.0032673 |
| GPT-6.3 Astra | 102 (2) | 476,420 | 2,344.370 | unavailable |
| GPT-6.2 Sol | 43 (1) | 382,566 | 2,337.242 | unavailable |

One-shot OpenAI requests expose no actual token usage, cost or sampling
seed. No dollar-normalized comparison. The ledger below separates search
counts, labels, guest games and example updates; these do not convert to
one another. Selected elapsed times exclude unmetered work such as manual
ports and review. See also [reproduction and identities](reproduce.md).

* D10 eight short builds 129.632 s and eight long checks 648.307 s summed;
  D19 nine builds and JIT checks 1,003.587 s summed. Separate diagnostics.
* D13 210,452,648 host counts; 135 primary / 104 audit labels. D18
  56,062,102 counts; 68 / 136 labels. Label batch seconds D13 6.812 /
  16.460; D18 3.656 / 19.755. No new teacher labels for D19–63.
* D17 32 control + 128 match games, 438,934,402 + 1,871,864,732 guest
  counts and the same work replayed on host. Game/replay seconds on six
  workers 99.987/32.681 and 427.438/109.467. Single look closed.
* D20 failed run charged its full 20,695,976-count upper bound plus
  20,695,976 for D20b. D21 21,014,788 dense oracle counts, four JIT
  passes and one interpreter (487.575 s). D22 diagnostic 9.570 s.
* D23 14,533,916 host counts, extraction 24.279 s, assignment 0.25 s
  within 24.552 s fitting, 73,400,320 updates. D24 one 20,695,976-count
  replay and 128 singles (25.071 s), 16 joint evaluations (5.376 s).
* D25 24,674,190 counts including control; sampling/search 16.569/15.975 s.
  52,428,800 updates, preflight 2.120 s, fit 19.100 s, scoring 25.823 s.
* D26 73,759,642 / 74,552,087 counts including warm-ups, observer and
  real aborts on the two blocks (15.438 / 15.987 s including compiles).
  Four author requests, 20,654 bytes, 33.350 s summed, 22.932 s wall.
* D27 9,753,631 / 9,954,565 counts including warm-ups and all three
  fork depths (21.709 / 21.572 s including compiles). Twelve requests,
  22,230 bytes, 37.227 s summed. Seal including design audit 29.704 s;
  final scoring 27.251 s. Offline replay passed in 27.912 s.
* D28 20,695,976 host traffic counts (6.892 s). Four author requests,
  11,162 bytes, 326.327 s summed, 138.511 s wall. P/G/Q summed builds
  and short checks 35.753 s, diagnostics 33.970 s, full handoff and JIT
  including second workload 201.344 s. Q interpreter 476.930 s.
* D29 [Q bill](pilot/benchmark/Q.bill) / [R bill](pilot/benchmark/R.bill):
  128 games each, 1,659,426,590 / 1,562,923,397 guest counts and the
  same work replayed on host (17,696 / 16,943 searches). Six workers per
  row concurrently. Games 548.060 / 523.379 s, replay 146.323 / 141.001 s.
* D30 strict Q/R: 14,785,508 guest counts each (126.887 / 130.818 s).
  MAME Q/R/R+37: 1,331,200 each (263.163 / 279.397 / 284.523 s).
  Infrastructure preflight included a separate R boot and NEW_GAME.
* D31 [design](pilot/lanes/design.json) and [checks](pilot/lanes/checks.json):
  17,966,596 + 20,695,976 = 38,662,572 host counts, 29.024 + 6.584 s.
  Initial nomination 63.468 s; solve repeated for scoring and offline audit.
* D32 four builds 29.254 s summed, audits and short tests 52.507 s,
  full handoff and second workload 399.359 s. Main 299-case suite
  20,947,568 counts per host and guest per arm. J interpreter 216.883 s
  (three concurrent suites), strict 14,785,508 counts/64.392 s and
  MAME 1,331,200/161.272 s. Separate fresh-root replication.
* D33 9,734,370 / 9,649,050 host counts with warms (10.423 / 10.606 s
  including compilation). Choice 4.400 s; offline reconstruction 8.375 s.
* D34 11,234,974 / 10,966,566 host counts including 14,992 / 13,237
  experimental paths, shared at reduction two, and all controls. Runs
  23.102 / 22.067 s, choice 2.806 s, scoring 5.683 s, offline 5.510 s.
* D35/b 5,734,400 + 8,799,516 + 6,162,060 = 20,695,976 host counts
  (2.947 / 5.818 / 2.882 s, compilation and analysis excluded).
* D36 four writer calls, 7,338 bytes, 248.261 s summed, 107.171 s wall.
  Routing seal 0.216 s, scoring 1.758 s, offline replay 1.803 s.
* D37 build 6.580 s, one additional failed reader boot with no search,
  audit and short tests 16.338 s; handoff/JIT 69.683 s, interpreter
  195.932 s (20,947,568 counts per guest core). Separate fresh-root run.
* D38/b 20,695,976 host counts (3.464 / 10.539 / 3.264 s); seal
  5.989 s after the reader stop, scoring 6.549 s, offline 6.646 s.
* D39 four builds plus B identity 24.321 s, five host streams
  (103,479,880 counts) 65.374 s, diagnostics and short checks 72.577 s,
  full handoffs / JIT 302.992 s (four × 20,947,568 main guest counts).
  Twelve routing calls: 19,846 bytes, 26.610 s summed, 11.809 s wall.
* D40 four author calls: 10,298 bytes, 109.202 s summed, 54.257 s wall.
  Four builds 26.280 s, host traces (82,783,904 counts) 80.133 s,
  diagnostics and short checks 67.412 s, handoffs / JIT 278.273 s.
  G interpreter 193.732 s (20,947,568 counts per main guest run);
  fresh-root chain 136.406 s including one more host trace.
* D41 table enumeration and comparison 3.888 s. 20,695,976 host counts
  (3.675 / 12.048 / 3.409 s); seal 21.594 s, scoring 23.459 s and
  offline replay 23.272 s.
* D42 first launch stopped before a search. G 20,695,976 counts, audit
  and compact 20,664,083 each, total **62,024,142**. Collection 9.667 s
  baseline and 8.488 s active, seal 5.815 s, offline replay 8.830 s.
* D43 [G bill](pilot/tempo/G.bill) / [R bill](pilot/tempo/R.bill):
  128 games each, 1,694,722,363 / 1,735,044,842 guest counts, same work
  replayed on host (17,930 / 19,130 searches). Six workers per row
  concurrently. Games 562.076 / 557.956 s, replay 160.108 / 172.802 s.
* D44 strict G/W 20,947,568 counts each (150.918 / 149.872 s), MAME G/W
  1,789,995 each (362.794 / 285.534 s). Failed W boot 6.477 s and
  passive W boot 12.641 s, zero counts on both.
* D45 host 113,911,685 / 118,226,944 counts including both controls
  and S, **232,138,629** total. Collection 9.797 / 10.425 s.
* D46/b host 158,680,332 / 156,414,162 counts, **315,094,494** total.
  Collection 25.931 / 28.233 s. The first transfer build and build-path
  diagnosis cost zero search counts. Twelve requests including three
  errors, 26,158 bytes, 31.349 s summed, 14.658 s wall including seal.
  Scoring 8.261 s; offline replay 8.286 s.
* D47 G 20,695,976 and two P passes of 20,665,143 counts, **62,026,262**
  total. Baseline 7.901 s, seal 3.038 s, active 14.303 s including audit
  of the seal, scoring 4.501 s, offline replay 4.371 s.
* D48 four writer calls, 11,506 bytes, 248.952 s summed, 131.379 s wall.
  Observer 20,695,976 counts, 7.269 s; scoring 0.276 s, offline 0.285 s.
* D49 four builds 26.349 s summed, diagnostics and short tests 121.674 s,
  handoffs / JIT 291.259 s, Y interpreter 187.718 s. Each main guest
  run 20,947,568 counts. Fresh-root chain 173.181 s, including G trace,
  Y guest exchange and update diagnostics and both short benches.
* D50 stored trajectories only, 0.951 s scoring, 0.927 s offline replay.
* D51 [Y bill](pilot/pace/Y.bill) / [R bill](pilot/pace/R.bill): 64 games
  each, 917,013,403 / 830,777,741 guest counts and the same work on
  host (9,477 / 8,989 searches). Six workers per row concurrently.
  Games 293.014 / 269.733 s, replay 80.212 / 76.832 s. D17 160 +
  D29 256 + D43 256 + D51 128 = **800 development games**.
* D52 strict Y 20,947,568 guest counts (133.303 s); MAME 1,789,995
  (273.192 s). Reused D44 control and D48 host counters.
* D53 [capture](pilot/inherit/capture.json): full / cold / last / crossed
  100,425,351 / 18,955,780 / 32,838,031 / 59,777,923 host counts,
  **211,997,085** in 1,900 searches. Collection 75.556 s, scoring
  4.971 s, offline replay 4.983 s.
* D54 collection 206,986,731 host counts including 86,460,114 warm,
  37.190 s. Sparse dual / plain repeats 120,526,617 / 13,965,237
  (24.316 / 5.484 s). Total **341,478,585**, 3,052 searches.
* D55 four author calls, 10,572 bytes, 366.875 s summed, 193.558 s wall.
  Original and resumed captures 12.176 / 32.338 s. **135,857,136** host
  counts in 1,387 searches: 135,086,564 retained plus 143,972 discarded
  and 626,600 repeated. Scoring 9.249 s, offline replay 9.492 s.
* D56 four builds 25.897 s summed, four successful audits 124.269 s.
  Additional failed reader: 25,600 host calls, zero guest searches,
  elapsed not recorded. Handoffs / JIT 287.412 s, P interpreter 186.839 s
  (20,947,568 counts per main guest run). Fresh-root chain 209.987 s.
* D57 strict P 20,947,568 counts (86.246 s), MAME P 1,789,995
  (182.464 s). Complete histories 100,425,351 each Y / P (56.060 /
  56.726 s), **223,588,265 guest counts** total. Reused D52 timing
  controls and D55 counters. Scoring 19.407 s, offline replay 19.669 s.
* D58 design 171,578,160 host counts (33.308 s), transfer 167,902,578
  (38.789 s, includes checking selection), **339,480,738** total.
  Four workers. Scorer correction used only stored events. Offline
  verification 9.245 s.
* D59 **594,160,966** host counts in 5,391 searches. Chronological
  339,480,738; truncated 35,225,286; successor EE / FE / EF each
  37,856,322, FF 37,856,224, extended EE 68,029,752. 20,898 additional
  survey probes. Four workers, collection 111.606 s, scoring 1.815 s,
  offline replay 1.827 s.
* D60 four author requests, 14,898 bytes, 70.804 s summed. Issuing,
  sealing and verifying 57.646 s wall. Stored searches only, scoring
  6.675 s and offline replay 6.852 s.
* D61 **735,650,345** host counts in 7,166 searches. Chronological
  339,480,738; early 35,225,286; ten successor states 360,944,321.
  Repeated 20,898 survey probes. Four workers, collection 146.529 s,
  scoring 2.500 s, offline replay 2.381 s.
* D62 four author requests, 9,302 bytes, 235.750 s summed, 135.527 s
  wall. Stored streams only. Synthesis and scoring 0.128 s, replay 0.136 s.
* D63 four builds 26.942 s summed, host traces 97.853 s, guest audits
  91.440 s, handoffs including JIT 286.027 s. Per arm: 20,695,976
  host counts in the three streams, 147,456 guest counts in the short
  searches, 5,164 in the count checks and 20,947,568 in the full JIT.
  Count checks also run once on P. Isolated compiler preflight unmetered.
  D interpreter 20,947,568 counts (184.135 s). Fresh root through
  P 210.489 s, then D build, trace and audit 5.709 / 22.259 / 21.197 s.
  Total wall time lost at the reporting error; offline repair unmetered.
