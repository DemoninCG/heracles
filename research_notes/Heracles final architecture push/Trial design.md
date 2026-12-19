# Trial design: one challenger, one decision, then freeze

## What do the v3.2 diagnostics actually localize?

### Takeaway

Use them to nominate situations to replay. They identify disagreement and stakes under particular teachers. They cannot tell whether representation, data, pruning, time or implementation caused a miss, how often it matters in play, or whether changing it wins games.

### Cited Findings

- Read-only audit of the **working tree** over `be3baf4` (including local scripts/results). [Main metadata][meta]: seed 20261216, three workers, 100k host nodes, Stockfish 19 and Patricia 5.1 depth 14. Of 1,440 unique starts, 1,320 come from `targeted_d6`, **part of the 5.57M development corpus**, all with clocks `0 1`; 120 are old openings. [Sampling][sample] excludes single legal moves. [Training provenance][corpus], [FE teachers][fe]. The [240 extra positions][extra] are distinct from these, selected for checks or heuristic captures from played games, potentially many per game. [Extractor][extract]. Neither mixture estimates deployment prevalence.
- Reproduce with Python `chess==1.11.2`, `json.load` of [main][rows] and [supplement][extra] `results.json` (SHA-256 prefixes `bcca95252c97eb14`, `00e8ecdba5dbcdea`). Keep rows containing `sf` (1,439 main); group by `sf.gap >= 100`, count false `sf.match`, average `sf.cp_loss` overall and on misses, average `sf.wdl_loss_pp` overall:

  | SF gap (cp) | misses | mean cp | cp/miss | ≥100 cp | WDL loss (pp) |
  |---|---:|---:|---:|---:|---:|
  | ≥100 | 57/224 | 74.45 | 292.56 | 40 | 1.192 |
  | <100 | 704/1,215 | 24.43 | 42.16 | 63 | 1.380 |

- **“Only move” selects expensive misses.** With consistent root scores every non-best loses at least the best–second gap, and mean loss = miss rate × conditional severity. Here SF MultiPV2 selects; a separate single-PV search **one ply later** grades misses, exact matches get zero, gains are floored away and losses capped at 1,000. Hence no strict floor: 17/57 fall below 100; 128/761 total misses have `played_cp > best_cp`. Only 12 of SF's 103 ≥100 losses also reach 100 for Patricia (24 total, different scale). [Scorer][scorer], [rows][rows]. Even WDL is [Stockfish self-play calibration][wdl]; queen endings average 78.4 cp but 0.019 pp versus advanced passers 41.0 cp and 3.759 pp. [Report][report]
- [Posthoc][post] calls 61 high scores “deliver mate”; `b=chess.Board(r['fen']); b.push_uci(r['her_move']); b.is_checkmate()` gives **6** among those 61. The [excluded row][error] is another immediate mate (`Qc1#`). All 14 “avoidable” transitions (`best_cp > -9000`, `played_cp <= -9000`) started at SF `wdl_best=0`. No demonstrated salvage. [Rows][rows]

### Inferences

Use a fresh, blinded **paired signed** diagnostic: on 400 ordinary roots (one random eligible turn per independently sampled development game), plus 100 separately reported stress roots, restore identical history/state; switch one thing only. Log unchanged moves as zero. Grade the union of proposed moves symmetrically, including teacher-best: exact terminals first, then independent cleared single-thread child searches at identical limits/POV, deeper second-engine check on the 50 largest absolute swings **and** 50 random disagreements. Report mean candidate-minus-control expected score, repairs/new errors, disagreement and uncertainty resampled by source game; separate winning/drawn/lost, teacher conflict and gap strata. Match controls on phase, baseline advantage and legal count. At paired SD 6 pp, 400 independent roots give roughly ±0.59 pp (measure actual SD). No summing move losses into game gains.

### Gaps

[Workers][workers] reuse engines without `ucinewgame`; [row bootstrap][boot] ignores common origins. The archived FENs lack prior search states. [Partial-iteration salvage][salvage] can change the final move after the last `info`; [UCI][uci] only prints `bestmove` afterwards. Thus `her_score`/`her_nodes` need not describe the final choice/work. Add final-result telemetry before interpreting calibration.

## Which comparisons are executable, independent and correctly timed?

### Takeaway

Use host games to isolate decisions and Max Plus to price them. **Neither existing runner implements book-off cyclic application-clock H2H.**

### Cited Findings

- [node_match.py][node] supports one common node cap, reversed colours, replay since FEN, rule claims, 400-ply draws, `--fresh-games --results` and [pair variance][pairs]. Host [TT is 2 MiB][hosttt]; `go nodes` bypasses timing and book; clock mode divides by 28 without moves-to-go. [UCI][uci]. Both searches [poll every 64 nodes][poll]; use multiples of 64. `ucinewgame`/Mac new game clear TT and [history][history], not the separate [256 KiB eval table][cache]. Comparing saved [fresh][fresh] and [reused][reuse] runs by FEN, **101/1,189 score vectors, 74 pair sums differ**; process state matters, mechanism unproved.
- [sprt.py][sprt] supports depth, movetime or Fischer (`remaining/26 + .75 increment` before clamps, increment before flag, grace and floor). `1800+30` starts near 91.7 s soft. Use `--no-sprt --no-adjudication` even for screens: default ±750/near-zero streaks and 220-ply cutoff depend on score scale. [Old log][adj]: 877/1,200 evaluation adjudications; [playout][play]: 939 mates, 261 draws. [rr_heracles.py][rr] counts supplied moves, divides by moves-left +1.5, caps soft at 200 s and explicitly enables book; its [48 scored anchor games][anchors] are a different experiment.
- [Application][app] initializes and adds 432,000 ticks per 40 own moves, carrying remainder. [Allocator][poll] starts at `floor((432000−120)/42)=10282` soft, 20,564 hard: 170.94 s soft at 60.15 ticks/s, ~102,564 nodes at 600 NPS **before** [trend, dominance and predictive stopping][salvage]. [Bench][bench] is three perfts and six 180-tick searches. [Mailbox][mail] accepts supplied limits, book off unless `0xffffffff`, omits UI callbacks; [driver][driver] already exposes boot snapshot restore, TT size, moves, node limits and ticks.

### Inferences

Add cyclic paired mode. Restore each image's boot snapshot **per game**, new game, replay legal prefix from start on both and referee ([FEN resets history][fen]); preserve caches thereafter. Count forced moves toward period, zero charge. Use each build's own integer allocator, charge returned ticks, flag exhaustion **before** refill rather than UI's 60-tick rescue. No ponder. Pin emulator/ROM, JIT flags and 0.95 scale. Randomize pair order/first colour. Persist IDs, hashes, moves, clocks, soft/hard, nodes, depth, stop reason, TT, faults and terminations. Fail closed on missing games; replay infrastructure failures by ID only. Score illegal/flags as losses; publish claim/cap counts and pessimistic capped-game sensitivity.

### Gaps

This estimates headless application timing. Verify UI overhead and flag sensitivity separately, including literal 7,200 s × 60.15 versus the app's ×60. No long cyclic paired variance measured here.

## How much evidence buys a decision, and when do we stop?

### Takeaway

Spend scarce independent openings on one locked package versus shipped 3.2. Treat every earlier decision as selection, including negative cuts; [optimizing noisy validation results biases the winner][selection].

### Cited Findings

- Opening audit: key `tuple(chess.Board(fen).fen().split()[:4])`. [Default][deck] has 300 unique keys, all 120 oracle openings included; [generator][gen] filters material, not evaluation. [Old 800-game batch][old] needs 400 pairs: [queue][queue] wraps after 300. [Stage files][stages] 50/100/150 are mutually disjoint but overlap default by 12/25/33. Do not infer the identity of the [610 reported pairs][release] from default.
- [Fresh][fresh] and [4,800][later] JSON `pairs[].fen` each have 1,189 unique keys, zero intersection with each other or default. Yet reconstruct each first eligible TSV line per endpoint using [generator][confirm] and [pinned TSV hash][tsv]; index its board after six plies. **142** six-ply keys shared, covering **1,070/1,189 and 1,090/1,189** starts; 617 and 610 respectively descend from default keys. Shared ancestry needn't imply identical outcomes, but endpoint exclusion alone misses it.
- [Local LLR][llr] uses smoothed single-game WDL and plug-in normal variance, not [Fishtest's constrained pair likelihood][fish]. [Checks][stop] occur as games finish, including incomplete pairs; lower boundary even says “H0 REJECTED (FAIL)”. **Exact counterexample**, no matches: independent openings, equiprobable WW or LL for challenger (null mean .5), one worker. Start mass 1 at `(w,l)=(0,0)`; split surviving mass equally to `(w+2,l),(w,l+2)` 600 times. Absorb at first `sprt_llr_trinomial(w,0,l,0,20)` outside ±ln(19) (checking each intervening game gives same result). Upper mass **0.13570**, not nominal .05. This disproves general calibration, not an estimate of historical error.
- Score `Y=(points as White + points as Black)/2`. Expand pentanomial counts at `0,.25,.5,.75,1`; sample SD [90k FESQ][fesq] `[23,63,122,69,23]` .257, [90k FE][fem] `[11,43,107,89,50]` .261; [fresh narrow intervention][fresh] .079. Invert rounded [60+1 paired endpoints][play] via [score transform][pairs]: `(score(hi)−score(lo))√600/3.92 ≈ .258`; [release][release] similarly .271. Plan **.30**, not a bound. [Normal planning][power]: 95% half-width `196s/√n` pp; two-sided 5%, 80% detectable shift `≈280s/√n` pp. At 96/300/1,800 independent pairs: ±6.0/3.4/1.39 pp, detectable 8.6/4.85/1.98 pp. One pp costs ~7,060 pairs.
- [Earlier search trials][old] cut arms using pooled WDL; trend timing remained individually inconclusive. [Threat/7th-rank][bundle] was tested jointly. Redistributing credit among components from those results would confound selection and interaction.

### Inferences

**Example closed budget; all numbers below are proposed gates.**

1. Register one architecture A, data change D, pruning P, time T, controls, order, limits and one implementation pass. Retire all old decks, inspected labels and holdouts to development. From new PGNs preselect nonterminal ten-ply starts, one random line per eight-ply board family; exclude known historical starts/prefixes, deduplicate transpositions, group source games, mirrors and siblings before splitting train/diagnostic/screen/final. Lock sampling weights, seed and checksums; blind final IDs/results. Infer only to this opening distribution. Check broader six-ply/ECO clustering.
2. **A × D:** four matched cells × two seeds × 500k rows × 10 epochs; cap new labels at 100k. Fix examples for label swaps, equalize total weight/updates for sampling changes. Separate initialization/order RNG and external group split ([trainer][train] shuffles rows 95:5 and shares RNG). Compare float→export drift, ranking, scale and signed diagnostic across seeds. Allow at most four full fixed-seed fits (5.57M × 40 epochs each); advance only reproducible directional improvements, allow joint-only benefit. [Old MSE reversals][tried] argue against scalar selection.
3. **Cost and mechanism:** clean matched compiler/flags, unity, linkage, weights, layout and no-op control; [host dependencies][make] omit generated weights, [Mac][cmake] links [hand assembly][asm]. Require perft and C↔68k move/score/node parity for each port. On 32 phase-balanced roots compare equally implemented kernels plus shared optimized paths, cycles/call × measured calls and whole-search ticks; bracket achievable cost before one optimized prototype. Check boot, stack/heap, [actual TT fallback][tt], stock 4 MiB/800 KB ([7,680 bytes free][space]). Park unpriceable ports as engineering risks. For P, replay 100 sampled firings from cloned pre-decision state with just that skip undone at original depth/window; count changed bounds, root reversals, verification nodes and common-path cost. For T replay ±25% budgets from identical states, then measure displaced later work, hard stops and flags over complete periods.
4. **Host:** up to four × 96 common pairs at 102,400 nodes (A,D,AD vs refit control; P on selected model). Add asymmetric caps: 160 pairs identical incumbent 128,000 vs 81,920 nodes. Total ~13.5 billion nodes at 120 searched plies/game. Local value `b=100(mean Y−.5)/ln(128000/81920)` pp/log-node; SE ~5.3 at SD .30. Screen via fixed-node margin + `b ln(NPS ratio)` across cost envelope, bootstrap pairs jointly. This assumes locally log-linear returns transferable from incumbent; slope uncertainty alone costs ~±0.51 pp at +5% speed. No extrapolation across changed node definitions; directly time those finalists. Prefer simplest reproducible positive central estimate; park if even optimistic cost fails. Never reject on slow reference alone.
5. **Mac:** 16 A/A pairs for symmetry/runtime, then selected model M vs shipped and M+P, M+T, M+PT each vs M on 96 common pairs. Fall back to shipped M if no model clears screening. Inspect paired interaction `PT−P−T+control` on score scale (control .5); compare arms via within-opening differences, not separate error bars. Keep only positive incremental packages with mechanism support; within one paired SE prefer simpler. If none qualifies retain incumbent. Including **1,800 fresh final pairs**, ceiling 4,400 Mac games. At assumed 21,600 emulated seconds/game and [2,044× aggregate][play], ~13 wall hours; re-cost from pilot before unsealing.
6. **One fixed look.** Lock binaries before release of the final deck. Report five counts, margin `100(mean Y−.5)` and two-sided [95% t interval][ci] across independent families; also bootstrap broader clusters (10,000 whole-cluster draws). Ship only if lower bound >0, point ≥+1 pp, cluster and pessimistic-cap checks remain positive, and correctness gates pass. Sparse (<30 non-neutral families), incomplete, sign-fragile or inconclusive: park, retain 3.2. No runner-up, extension or retuning. Freeze selected semantics, quantization, interfaces, memory and golden traces; subsequent superoptimization must reproduce decisions at fixed work.

### Gaps

Independent family supply, target SD, throughput and realizable optimized costs require the pilot. If resources fall short, reduce scope before locking or retain baseline; repeated deterministic games cannot restore precision.

[meta]: ../../heracles/match/style_v32_analysis/summary.json#L2-L19
[sample]: ../../heracles/match/style_oracle.py#L84-L181
[corpus]: ../../docs/AGENT_DISCUSSION_68K_NNUE.md#L646-L659
[fe]: ../../docs/AGENT_DISCUSSION_68K_NNUE.md#L808-L822
[rows]: ../../heracles/match/style_v32_analysis/results.json
[extra]: ../../heracles/match/style_v32_supplement/results.json
[extract]: ../../heracles/match/style_oracle_supplement.py#L47-L89
[scorer]: ../../heracles/match/style_oracle.py#L519-L573
[wdl]: https://github.com/official-stockfish/WDL_model#generate-sf-wdl-model-based-on-data
[report]: ../../heracles/match/style_v32_analysis/full_report.md#L110-L125
[post]: ../../heracles/match/style_posthoc.py#L41-L59
[error]: ../../heracles/match/style_v32_analysis/results.jsonl#L1096
[workers]: ../../heracles/match/style_oracle.py#L410-L419
[boot]: ../../heracles/match/style_oracle.py#L646-L655
[salvage]: ../../heracles/engine/search.c#L1083-L1162
[uci]: ../../heracles/engine/uci.c#L218-L292
[node]: ../../heracles/match/node_match.py#L26-L107
[pairs]: ../../heracles/match/node_match.py#L112-L122
[hosttt]: ../../heracles/engine/uci.c#L142-L150
[poll]: ../../heracles/engine/search.c#L115-L175
[history]: ../../heracles/engine/search.c#L105-L113
[cache]: ../../heracles/engine/eval.c#L349-L369
[fresh]: ../../heracles/tuner/tb_trials/results/wdl_bound_fresh1200.json
[reuse]: ../../heracles/tuner/tb_trials/results/wdl_bound_confirm1200.json
[later]: ../../heracles/tuner/tb_trials/results/wdl_bound_confirm4800.json
[sprt]: ../../heracles/match/sprt.py#L54-L165
[adj]: ../../heracles/tuner/tb_trials/results/wdl_small_68k_adjudicated.log#L121-L125
[play]: ../../heracles/tuner/tb_trials/results/wdl_small_68k_playout.txt#L121-L126
[rr]: ../../heracles/match/rr_heracles.py#L126-L176
[anchors]: ../../heracles/match/rr_runs_v32/fit_heracles-mac-40in2.json#L1-L11
[app]: ../../heracles/mac/main_mac.c#L414-L475
[bench]: ../../heracles/match/bench_68k.py#L25-L64
[mail]: ../../heracles/mac/main_mac.c#L536-L590
[driver]: ../../heracles/match/mac_driver.py#L29-L155
[fen]: ../../heracles/engine/board.c#L284-L294
[selection]: https://www.jmlr.org/papers/v11/cawley10a.html
[deck]: ../../heracles/match/openings_6ply.fen
[gen]: ../../heracles/match/make_openings.py#L26-L49
[old]: ../../docs/ENGINE_RESEARCH_SURVEY.md#L230-L240
[bundle]: ../../docs/TRIED_IDEAS.md#L186-L197
[queue]: ../../heracles/match/sprt.py#L186-L201
[stages]: file:///home/corban/heracles_review_work/openings/
[release]: ../../heracles/README.md#L74-L78
[confirm]: ../../heracles/tuner/tb_trials/confirmation_openings.py#L14-L33
[tsv]: ../../heracles/tuner/tb_trials/README.md#L202-L216
[llr]: ../../heracles/match/sprt.py#L36-L51
[fish]: https://github.com/official-stockfish/fishtest/blob/master/server/fishtest/stats/LLRcalc.py
[stop]: ../../heracles/match/sprt.py#L242-L305
[fesq]: file:///home/corban/heracles_review_work/qq/match_FESQ_vs_FE.txt
[fem]: file:///home/corban/heracles_review_work/qq/match_FE_vs_D.txt
[power]: https://www.itl.nist.gov/div898/handbook/prc/section2/prc222.htm
[train]: ../../heracles/tuner/train_nnue.c#L759-L809
[tried]: ../../docs/TRIED_IDEAS.md#L44-L54
[make]: ../../heracles/engine/Makefile#L1-L15
[cmake]: ../../heracles/mac/CMakeLists.txt#L17-L33
[asm]: ../../heracles/mac/m68k_hot.S#L1340-L1364
[tt]: ../../heracles/mac/main_mac.c#L709-L738
[space]: ../../docs/TRIED_IDEAS.md#L256-L262
[ci]: https://www.itl.nist.gov/div898/handbook/prc/section2/prc221.htm
