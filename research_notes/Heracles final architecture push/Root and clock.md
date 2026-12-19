# Heracles 3.2: buying a root decision before the clock expires

## What decision and clock does 3.2 actually implement?

### Takeaway

Start with a root evidence log and a strict clock replay. The engine already rescues some unfinished work. It can also reject a completed head-to-head win while accepting an unverified fail-high, and the tournament harness runs a different clock from the Mac UI.

### Cited Findings

- The [1.0 review, §§1.3, 2.5, 3](../../docs/HERACLES_IMPROVEMENT_PLAN.md#L62-L67) found 23%/25% unfinished at 30k/120k host nodes on 60 openings and [proposed predictive stopping, salvage, fail-low time, shared allocation and 64-node checks](../../docs/HERACLES_IMPROVEMENT_PLAN.md#L147-L181). Several landed together; neither the [bundled changes](../../docs/TRIED_IDEAS.md#L242-L249) nor [isolated score-trend test](../../docs/TRIED_IDEAS.md#L182-L186) establish the marginal value of better scheduling.
- [search.c:817–875](../../heracles/engine/search.c#L817-L875): first legal child gets the parent window. Later moves get possibly reduced zero-window scouts; a reduced raise earns an unreduced scout, then a wider PVS re-search only if strictly inside the parent window. After unmake and stop check, **any** alpha raise updates `root_best_ok`, including `sc >= beta`. Conversely a finished scout vanishes if the subsequent re-search aborts. [Lines 1038–1091](../../heracles/engine/search.c#L1038-L1091): from d4, start at previous score ±25 cp, widen only the failed side by delta, grow delta ~2.5×. The single OK slot resets per depth, survives retries and can be overwritten. On interruption at d>1 a different move must reach the **previous depth’s** score. Depth stays old; score can become a bound. At d1 the stop bypasses this branch: an earlier child plus abort-return zero can be reported as completed.
- [Lines 1093–1169](../../heracles/engine/search.c#L1093-L1169): fail-low/drop, stability, winner effort and score trend modify soft time **after** a completed depth; normally stop at `92/128` of adjusted soft from d3, later on fail-low. Winner effort covers one child visit including its PVS retries; denominator includes *all* aspiration attempts. A costly restart can look like competition. A salvaged score feeds next-turn trend; [book and forced replies](../../heracles/engine/search.c#L986-L1036) return before updating trend or elapsed time.
- [Mac UI:414–493](../../heracles/mac/main_mac.c#L414-L493) calls [search_alloc_time:115–151](../../heracles/engine/search.c#L115-L151). Fixed seconds use 125% soft/100% hard; G/15 uses remaining/26 before clamps. Cyclic 40/2 starts at 432,000 nominal ticks per side; usable `U=R−min(R>>4,120)`, soft `U/(moves_left+2)`, hard `min(2×soft,0.6U)` before floors. Debits reported search ticks, substitutes 60 on exhaustion, adds 432,000 every 40 engine moves. [Human moves](../../heracles/mac/main_mac.c#L640-L658) bypass those debits. UI redraws on iteration callbacks; [mailbox SEARCH](../../heracles/mac/main_mac.c#L529-L590) takes precomputed limits, no redraw or abort callback, `0xffffffff` enables book instead of a node cap. [Driver:139–155](../../heracles/match/mac_driver.py#L139-L155) separates ticks from host wall time.
- [Anchor adapter:109–176](../../heracles/match/rr_heracles.py#L109-L176) counts the four opening plies, enables book, uses 60.15 ticks/s, `base=R/(moves_left+1.5)`, normally 1.05× base soft capped at 200 s, 2.1× hard with 340 s/45% caps and 1.35× soft floor; different under 120 s. Minimum debit 0.05 s, remaining floored to 1 s. [SPRT:80–116](../../heracles/match/sprt.py#L80-L116) instead uses fixed/depth or Fischer `R/26+0.75I` with clamps, **adds increment before** checking a 60-tick grace, floors remaining at 12. [Host UCI:243–292](../../heracles/engine/uci.c#L243-L292) uses ms, `/28`, ignores `movestogo`, sets both limits to `movetime` or leaves time disabled for [node matches](../../heracles/match/node_match.py#L26-L53). Last UCI `info` precedes salvage; [style_oracle:419–448](../../heracles/match/style_oracle.py#L419-L448) can attach final `bestmove` to stale depth, score and cumulative nodes.

### Inferences

Make one owner debit the whole interval through move submission, test flag **before** crediting increment/period, count prescribed book/opening moves and carry remaining ticks exactly once. Version the [mailbox spare 60 bytes](../../heracles/mac/mailbox.h#L26-L44) for clock mode, ticks/rate, remaining, increment, moves left, stop cause, completed vs chosen depth/bound and total ticks. Keep legacy preallocated budgets replayable. Disable score-based [adjudication](../../heracles/match/sprt.py#L133-L158) on partial/bound outputs.

### Gaps

[Hard checks every 64 nodes; UI poll every 512](../../heracles/engine/search.c#L154-L175) imply ~107 ms and ~853 ms at 600 NPS, not worst cases. Measure slow blocks, redraw, unwind and delivery on target. Reserve those costs, check before retries and after callbacks, tighten polling near expiry. Return a legal fallback immediately if slack is exhausted: [zero limit means unlimited](../../heracles/engine/search.h#L14-L34).

## How much unfinished work is actionable?

### Takeaway

The old quarter-budget observation survives a fixed-node cut. It is a poor estimate of recoverable tournament time. Repeated aspiration passes and interrupted verifications deserve priority over a blanket salvage change.

### Cited Findings

- **Baseline only**, working tree `be3baf4` plus local changes, SHA-256 prefixes `search.c 85e2f1c072cd`, `nnue_data.h ae3fb5ccca2e`. [Reproduction script:5–44](file:///tmp/opencode/hera-root/measure.py#L5-L44): sort local [3.1 anchor games](../../heracles/match/rr_runs_v31/games/) by filename; finished, result present, ≥40 plies. Replay with python-chess 1.11.2. Before Heracles turns from ply 13 with ≥2 choices, exclude first-four-field FEN matches to `openings_6ply.fen`, both `style_v32_{analysis,supplement}/positions.json` and earlier picks. For zero-based game `i` take eligible index `floor(n×(1+i%3)/4)`. [48 FENs](file:///tmp/opencode/hera-root/fens.txt), LF-final SHA-256 `91a7ca2cf8189d8b55dcad806ea6ed965a87dc64cb9e94bd903c4ecc6cdb1105`; ten opening IDs, one in check. Held out from those suites, no claim of NNUE independence.
- In `heracles/engine`, GCC 14.2 `-O3 -std=c99 -I.` with [Makefile sources](../../heracles/engine/Makefile#L1-L13), substituting [scratch search.c](file:///tmp/opencode/hera-root/search.c), output `/tmp/opencode/hera-root/probe`. Only log cumulative nodes at root attempt start/end, legal child/window, scout return/reduction, non-aborted child return, iteration and exit. Run scratch `measure.py probe` with `/home/corban/chessmaster/.venv/bin/python3 -B` (3.7 s search batch, serial, fresh process/FEN, 2 MiB TT, `ucinewgame`, no book, `go nodes 205696`). [Replay:74–131](file:///tmp/opencode/hera-root/measure.py#L74-L131) counts events strictly before each hard poll; tail = cut minus last finished depth’s cumulative nodes.

| Same 48 traces | Mean finished d | Pooled tail | No child finished in tail | ≥2 distinct finished | Salvage switches | Cut in retry |
|---|---:|---:|---:|---:|---:|---:|
| 30,000 → 30,016 nodes | 8.85 | 26.2% | 17 | 22 | 3 | 20 |
| 120,000 nodes | 11.90 | 26.1% | 17 | 27 | 3 | 23 |

- At 120k, 70.2% of tail nodes preceded or reached the last closed child. Across **all** depths 51.2% of nodes fell in attempts ≥2, 27.6% in ≥3 (sum attempt spans clipped at cut); 36.7% in completed failed passes, overlapping those counts. Of 610 adjacent completed same-depth pass pairs, 69 reversed failure direction. All three salvages were lower bounds; three different in-window leaders were rejected below the old score. Seven cuts caught a full-depth scout raise awaiting wider verification: two became next-depth winner, three did not, two remained censored. [Trace events and classification](file:///tmp/opencode/hera-root/measure.py#L81-L119).
- [Case 30](file:///tmp/opencode/hera-root/30.log#L1710-L1919): `8/5pkp/8/6p1/2b1P1P1/6RP/2R2P2/q2BK3 b - - 4 32`. d10 `c4e6` +70; d11 retry gives it +26, then `a1a4` +48 at node 119,966. At 120k the old +70 vetoes the switch. [d11 closes at 120,192 on a1a4; d13 chooses a1a5](file:///tmp/opencode/hera-root/30.uci#L10-L14).
- [Synthetic clock replay:53–72](file:///tmp/opencode/hera-root/measure.py#L53-L72), `ticks=floor(nodes/10)`, no prior-turn score, same FENs, opening **budgets** only: UI 10,282/20,564 soft/hard ticks hit hard 3/48, pooled tail 6.75%; adapter after four plies 11,512/20,451 hit hard 7/48, tail 10.1%. Soft exits have zero tail. [Archived 3.1 charges](file:///tmp/opencode/hera-root/measure.py#L27-L32) across 42 complete first periods averaged 7,027 s for 38 adapter moves.
- [All 48 reached d8](file:///tmp/opencode/hera-root/measure.py#L121-L125); cumulative `N8/N7` had median 1.58, empirical 10th–90th percentiles 1.14–2.59. At 120k only 41 next depths finished by 205,696; 13 changed winner, four of those winners had no finished visit in the interrupted depth. [Prefix/continuation comparison](file:///tmp/opencode/hera-root/measure.py#L113-L119).

### Inferences

Price work to the next defensible choice. Failed passes can seed TT and history; retry share is exposure, not savings. A high scout is a reason to finish verification, not permission to play it.

### Gaps

Cold FENs lose [repetition history](../../heracles/engine/board.c#L287-L294), variable node costs and warm state. No measured 3.2 clock distribution or independent move-quality labels here. Next-depth agreement is a mechanism check only.

## Which architectures merit a falsification test?

### Takeaway

Test A offline, then B before writing a custom root driver. C is useful only if a verified duel fits where ordinary search cannot deliver one. D determines whether saved time buys anything later.

### Cited Findings

- [Russell & Wefald §§3–5,8](https://ijcai.org/proceedings/1989/53.md) value both choices under the *later* estimate and explain why single-step lookahead misses enabling work. [Hay et al. §§3–6](https://arxiv.org/html/1207.5879v1) show context effects, discuss stopping, redistribution and reuse; their i.i.d. sampling bounds do not transfer to selective PVS.
- [Plaat’s MTD(f) implementation notes](https://people.csail.mit.edu/plaat/mtdf.html) describe threshold tests, memory and window-sensitive pruning. [Markovitch & Sella](https://cs.technion.ac.il/~shaulm/papers/abstracts/Markovitch-1993-LRA.html) classify extra effort by utility in checkers; [Yao et al.](https://arxiv.org/abs/2011.01112v1) schedule mandatory outputs plus input-dependent optional refinements under deadlines.

### Inferences

**A — Commit a verified pair without extra search.** After [unmake:859–874](../../heracles/engine/search.c#L859-L874), retain incumbent and two challengers separately from the completed-depth fallback. Record move, attempt, effective depth, pre-call window, reduction, return kind, score and cumulative effort across passes (~100 B static). On stop, first test *adding* switches only when both finished unreduced, in-window in the same attempt and challenger strictly beats incumbent; preserve legacy rescues as a separate ablation. Freeze the last coherent pair across retries; conflicting later evidence invalidates it. Replay prefixes against current salvage and last-complete-only. Stop if rare or net harmful after independently scoring changed pairs.

**B — Repair aspiration once.** At [search.c:1060–1078](../../heracles/engine/search.c#L1060-L1078), compare current ladder to one-sided escape to infinity after first failure, both sides open on reversal. Fail-high nominates a witness to verify first; fail-low requires competition, not just rechecking the old PV. Keep depth fixed. O(1) state; wider trees are the cost. Fork identical pre-retry states; count ticks to next verified switch or finished depth, including aborts. Reject if fewer passes merely move cost into larger trees or worsen regret at matched ticks.

**C — Optional two-move finish.** When another full iteration looks unlikely, compare normal continuation with one d+1 duel. Nominate a displaced PV or costly near-threshold rival. Use last two per-move costs, retry direction, legal count, depth parity and recent ticks/node to bucket conservative completion costs. At threshold `t` (fresh incumbent score or failed aspiration edge), seek `A≤t<B` with unreduced root-perspective `[t,t+1]` tests. Skip a known side; test the cheaper likely disqualifier first. Reserve enough for wider verification of both before switching. Never issue a zero-window search at ply zero: [non-PV pruning](../../heracles/engine/search.c#L545-L583) can bypass the comparison. Make the legal move, set stack and check context, call at ply one with negated window, then unwind. No fit: bank time on a game clock. Keep ordinary broad iterations earlier; budget two to four child calls, ≤1 KiB shortlist/cost bins. Fork at identical remaining ticks against ordinary PVS and simply putting rival second. Reject if verification seldom fits, ordering alone ties, or unseen third moves erase gains.

**D — Price optional work across turns.** At completion/retry boundaries compare stop, repair, duel, next iteration by `E[paired utility gain delivered by deadline] − λ × E[ticks spent including aborts]`. Use a tiny integer table of marginal value of a future tick by spendable reserve/moves left, with carry into the next period; update from actual debits. Protect minimum future response costs. Treat Fischer, sudden death and nonbankable fixed time separately. Replay sequential archived positions against baseline and shuffled equal-cost allocations; reject if gains disappear matching total spent, worsen time trouble or rely on knowing game length.

First estimate λ offline by moving one time quantum from a donor turn to a receiver in the same period. Use paired loss from stopping the donor early versus paired gain from extending the receiver, including zero and harmful changes. A hindsight optimum is only a ceiling. For deployable replay, choose from current observations alone, price the verification bundle jointly (expensive cases may be precisely the valuable ones), and never bank more than the actual clock balance.

### Gaps

**Shared gates.** Bounds describe this search only. Classify against the actual window; reduced fail-lows, unequal depths, contradictory intervals and mate bounds cannot certify a switch. Respect [check extension, IIR, TT and pruning](../../heracles/engine/search.c#L476-L600); [TT moves can change without scores](../../heracles/engine/tt.c#L90-L127). Never publish restricted/aborted root EXACT. Preserve ply, board/history, lazy accumulator and stacks; fork from identical TT, [eval cache](../../heracles/engine/eval.c#L349-L369), histories and clock, then charge downstream state effects. Keep bookkeeping root-only; verify actual TT allocation and [7,680-byte disk margin](../../docs/TRIED_IDEAS.md#L260-L261).

Predeclare unseen opening families and whole games, including checks, long endings and moves 38–41. Keep interrupted costs right-censored, unvisited moves unknown; randomly extend a subset offline to measure misses. Blind-score both choices at equal independent deeper effort; report signed expected-score regret over **all** roots, severe reversals, flags and uncertainty clustered by opening. Stop on any state/flag regression; at a frozen holdout size require the paired 95% lower bound on matched-spend regret reduction above zero to advance. Final gate: paired colors on [7.8336 MHz/4 MB](../../README.md#L23-L24) hardware or calibrated emulation ([~598 NPS benchmark](../../docs/TRIED_IDEAS.md#L291)), same book, no pondering, strict 40/7,200 s per side with carry; report actual total debits and leftovers alongside equal-clock results. Fixed nodes diagnose mechanisms; they cannot establish that trade.
