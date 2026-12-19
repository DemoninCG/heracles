# Heracles 3.2 — interior search and quiescence
> **Erratum — [clean 3.2 replication](Search%20replication.md):** The 98-halfmove control stops at depth 1 even for `go depth 2`; a null reaching 100 demonstrates a cutoff, not a lost game.
## Where does the search lose information or return a wrong result?

### Takeaway

**First remove impossible evasions before make/unmake.** A [baseline probe](#baseline-protocol) identified 954,964 such attempts with zero legal moves rejected. The strongest *decision* questions are whether a small negative history penalty deserves a whole ply, and whether material alone should both set stand pat and suppress the moves that might disprove it.

### Cited Findings

- **Entry.** Nonroot alpha-beta (AB) checks repetition/100 halfmoves and bare kings or lone minor versus king, then clips mate distance. Ply 63 returns static evaluation; otherwise check adds one ply while `ply < 2*root_depth`, **before** the horizon test. At positive depth only nonroot non-PV nodes accept sufficiently deep TT exact scores or proving upper/lower bounds. Mate scores are ply-adjusted. Outside check, even a shallow exact or directionally stronger bound can replace `eval` for whole-node pruning; `static_eval` still governs quiet futility. [Entry](../../heracles/engine/search.c#L443-L550) · [material](../../heracles/engine/search.c#L188-L201) · [TT](../../heracles/engine/tt.h#L39-L51)
- **Whole node.** Non-PV, phase >4, depth 1–4 can substitute material outside the window by 510–690 cp. Lazy/check entries mark the two-ply improving comparison unavailable. Non-PV outside check: reverse futility to d6 (`75d−20` if improving, otherwise `75d`), razor to q at d1/2 if behind by 300/450, then null if allowed, d≥3, `eval≥β`, own non-pawn besides king. No consecutive null; immediate fail-high cutoff, positive mate clamped to β. Failed null may supply a destination and/or mate warning. **After** these gates d≥4 loses one ply without a TT move, even in PV/check, before validating any TT move. [Constants](../../heracles/engine/search.c#L45-L60) · [gates](../../heracles/engine/search.c#L518-L606)
- **Picker.** Pseudo-legal TT → capture-history-adjusted tacticals (defer nonpromotions with victim type below attacker and negative SEE, buffer 32) → two killers → countermove → special, positive, zero, negative quiets → deferred captures. Escaping the null target and pushing to relative seventh bypass ordinary quiet pruning and reduction. Underpromotions, including captures, are emitted with *quiets*: tactical by flag if reached, but vulnerable to skipping that generation or tail. [Picker](../../heracles/engine/search.c#L609-L788) · [generator](../../heracles/engine/movegen.c#L417-L472) · [encoding](../../heracles/engine/types.h#L88-L95)
- **Before legality.** Non-PV, outside check, no mate warning, at least one legal result better than being mated: d1–4 can skip ordinary quiets at 3/4/7/10 quiets tried (improving 4/7/12/19) or `static+90+110d≤α`. History below `−1500d` after four legal moves through d3, quiet SEE below `−50d`, deferred capture SEE below `−80d` also prune. A checking move can disappear **before** check detection. First legal gets full window; later moves scout. At d≥3 outside check, ordinary quiets from legal move #3 **counting tacticals** use log-table reduction `R=table−PV+!improving−mateThreat−killerOrCounter−(history>>11)−givesCheck`, clipped to `[0,d−2]`. Reduced α-beaters repeat at full depth; inside-window results repeat full window. Fail-lows get neither. AB stores upper/lower/exact using searched depth. [Pruning and PVS](../../heracles/engine/search.c#L791-L929) · [fused legality](../../heracles/mac/m68k_hot.S#L2210-L2324)
- **Quiescence.** TT bounds at any depth, even PV, precede q’s checked repetition test. Checked q generates all evasions, no stand pat/delta/SEE, mates if none legal. Outside check, material may replace evaluation at ±450; stand pat cuts at β or raises α. Tactical TT move first, then victim-filtered captures and queen promotions; nonpromotions need `stand+MG(victim)+180≥α` and, if victim type lower, SEE≥0. No checking exception; exchange simulation ignores absolute pins. Move cutoffs store lower, completed improvements exact, no q upper write. Recursive non-check q has no explicit draw/mobility test; initial AB entry already performed draw checks. [q](../../heracles/engine/search.c#L275-L427) · [lazy](../../heracles/engine/eval.c#L373-L383) · [generation](../../heracles/engine/movegen.c#L317-L414) · [SEE](../../heracles/engine/board.c#L409-L545)

### Inferences

**Constructed regressions, separate from strength.** Cold `position fen …`, `go depth 1` or `2` ([UCI](../../heracles/engine/uci.c#L218-L269); measured via [same search API](#baseline-protocol)):

- `k7/8/1QK5/8/8/8/8/8 w - - 99 100`: both depths `c6b5`, 0; change 99→98 and both return `b6b7`, +28999 (mate). AB declares draw before testing mate. Only on `halfmove≥100 && in_check`, test for one legal evasion before returning zero, including checked q before TT. The mover can decline a claim. [FIDE 5.1.1, 9.3](https://handbook.fide.com/chapter/E012023) · [AB](../../heracles/engine/search.c#L476-L498)
- `8/k1P5/2K5/8/8/8/8/8 w - - 0 1`: d1 `c7c8q` +1170 **stalemate**, d2 `c7c8r` +700. After nonchecking promotion against a lone king, test king mobility before accepting a score. This catches the demonstrated horizon error; wider stalemate coverage and missing q underpromotions remain separate. [Mop-up](../../heracles/engine/eval.c#L189-L236) · [FIDE 5.2.1](https://handbook.fide.com/chapter/E012023)
- **Reachable by inspection:** `g1f3 g8f6 f3g1 f6g8` from start matches once. A cycle shortcut in search doubles as the Mac’s draw message/auto-reply stop, before threefold. Also null increments halfmove and enters repetition history: a synthetic pass at 99 produces zero. Separate game claims from path cycles; test a null-history barrier and clock isolation independently. [History](../../heracles/engine/board.c#L1000-L1053) · [display](../../heracles/mac/main_mac.c#L367-L381) · [auto-reply](../../heracles/mac/main_mac.c#L654-L657) · [FIDE 9.2](https://handbook.fide.com/chapter/E012023)

### Gaps

No incidence estimate for these terminal cases. A twofold search convention and an invalid game adjudication have different consequences.

## Which cheap decisions deserve experiments?

### Takeaway

Test exact evasion filtering first, then two selective audits and one sibling exception. The apparent null-refutation opportunity shrinks sharply once earlier cutoffs are counted.

### Cited Findings

#### Baseline protocol

One single-thread host observation (2.77 s including compile), current working sources over `be3baf4`, default flags, temporary instrumented [unity translation unit](../../heracles/engine/engine_unity.c), GCC `-O2 -std=c99`. Take [positions.json](../../heracles/match/style_v32_analysis/positions.json) indices `i%120<3` (36 FENs). Clear context, histories, evaluation and 2 MiB search tables per FEN; `search_go` with only `max_nodes=100000`, book off. Count at the sites below without changing decisions. **3,508,226 reported nodes**, 960,661 q entries; 772,812 were direct AB horizon calls, counted in both functions. Constructed depth probes excluded. These are visited events, including repeated positions, not independent errors. [Counters](../../heracles/engine/search.c#L287-L289) · [handoff](../../heracles/engine/search.c#L472-L499) · [limits](../../heracles/engine/search.h#L14-L23)

1. In check, count just before [AB make](../../heracles/engine/search.c#L820) and [q make](../../heracles/engine/search.c#L398): 1,376,501 attempts, 1,106,440 illegal. Rule 1 below predicted 845,717 AB + 109,247 q rejects, **86.3% of illegals**, no false rejects, 82,120 checker lookups. A destination-only geometry control rejected 558,318.
2. Of 804,669 [reduced scouts](../../heracles/engine/search.c#L829-L855) including root, **266,749** lost a ply solely from `−2048<history<0` versus zero, recomputing R after clipping. Arithmetic `>>11` maps −16 to −1 but +16 to 0. Only 118 reductions had history exactly −1. Overall 19,991 triggered full-depth scouts; 5,798 still beat α. [History bonuses](../../heracles/engine/search.c#L55-L57)
3. Shadow full evaluation on copied boards with a fresh spare accumulator and normal phase scaling: on **1,924/52,529** lazy-low q calls full score exceeded α; **457/14,933** lazy-high calls fell below β. In 8,901 low calls at least one legal SEE≥0 nonpromotion capture failed material delta but passed full-evaluation delta at incoming α; 4,238 at AB horizon. These are local disagreements. [Scoring](../../heracles/engine/nnue.c#L786-L789) · [scaling](../../heracles/engine/eval.c#L357-L365) · [delta](../../heracles/engine/search.c#L326-L395)
4. At d3–6 `nd=max(0,d−1−R)=0`; [null](../../heracles/engine/search.c#L567-L594) clears `child_best`, [q](../../heracles/engine/search.c#L343-L426) never writes it. Of 69,435 completed null failures, 63,772 had `nd=0`; only 4,523 of those actually cut on a searched q move. Of 2,973 ordinary captures targeting our N/B/R/Q, only **412** reached normal quiet generation. Across all null failures the [existing handoff](../../heracles/engine/search.c#L920-L929) supplied 1,962 moves. Rule 4’s *real sibling* trigger instead reached 3,879 quiet-tail skips; 2,302 top candidates passed SEE≥0 before legality.
5. **Lower priority: expanding q checks.** At the direct AB horizon, on either [SEE rejection path](../../heracles/engine/search.c#L331-L395) with `stand≥current α−96`, shadow-make on a copy the first nonking reject geometrically attacking the king from its destination (`DELTA_ATK & PC_ATK_BIT`). Of 14,908 candidates, 9,904 gave legal check and **zero** immediately mated (`movegen_legal` empty). This tests neither discovered checks nor longer combinations; it prices the extra evasion trees a broad exception would invite.

### Inferences

**1. One checker suffices.** At both make sites, only in check, bypass king moves and EP. Lazily get `c=find_lva(sq,b,king,enemy,&pt)` once on intact occupancy. Keep `to==c || (slider(pt) && step(king,to)==step(king,c) && to strictly between king and c numerically)`; fall back if no checker found. Every ordinary nonking evasion must neutralize even this one checker. Still run normal legality for pins/double checks. Filter **after picking** to preserve tie order. [Existing assembly](../../heracles/mac/m68k_hot.S#L504-L627) · [step LUT](../../heracles/engine/board.c#L113-L137)

Price model per reported node: `0.272×avoided make/undo − 0.0234×lookup − 0.392×test` cycles before common-path spills. Compare `DELTA_ATK[to−king+128] & (N|B|R)` alone with same bypasses. Reject on one lost legal move (stress EP, double checks, promotions, blocks), trace difference, or no whole-search cycle saving. Promote fastest bit-identical variant.

**2. Audit a reduction that erased our next turn.** Interior non-PV d3–5, ordinary nonchecking quiet, no mate warning, `−2048<h<0`, pre-history R exactly `d−3`: child now gets d1. Once per parent, if `α−24≤sc≤α` outside mate range, retry d2 zero-window; if successful use normal full-depth verification unless d2 already full. A bit and comparisons; extra subtrees dominate. Bound proximity may merely reflect clipping. Replay 256 triggers from pre-scout state at nominal depth versus same-cost first eligible fail-low ignoring proximity. Drop unless more confirmed reversals per extra node; compare simply neutralizing that history bin. [PVS](../../heracles/engine/search.c#L830-L855)

**3. Verify contradictory lazy stand pat.** Only inside the lazy branch on direct AB horizon entry after a real move with valid parent static. `p=−eval_stack[ply−1]; if (low && p≥α−95) || (high && p≤β+95): stand=eval_position(b)` before cutoff **and** victim selection. Carry one origin bit; exclude razor, null and recursive q (stale parent). Price: two reads/comparisons on lazy hits, one evaluation per trigger. Captures can invalidate the prior. Replay low/high separately against full-static q and equal-call random verification; stop if no enrichment in changed q bounds surviving parent backup. [Parent validity](../../heracles/engine/search.c#L518-L542)

**4. Rescue one threatened sibling.** Non-PV d1–2 outside check/mate warning: clear a reply slot before first legal child; record only actual AB/q move cutoffs, including tactical TT fast path. On fail-low above losing mate, keep the ordinary capture destination if still our N/B/R/Q after undo. At first [generated-tail LMP/futility stop](../../heracles/engine/search.c#L791-L804), scan remaining suffix including trigger, exclude TT/killers/counter, take highest-history escape from that square, try only if SEE≥0, then close quiets. No regeneration. One move per ply (128 B), a cold scan, one SEE and at most one extra child. First sibling may have opened the attack. Compare first discarded safe quiet and null-only handoff separately; reject unless verified cutoffs per cycle improve.

Keep this slot independent of `child_best` so recording q cutoffs cannot silently enable null escape. A TT move alone is weak evidence: [same-key protection](../../heracles/engine/tt.c#L108-L127) can change a move while retaining an older bound. For a provisional 1% work budget, 2,302 rescues allow ~15 average-node equivalents apiece before gate costs or downstream savings, using the [probe denominator](#baseline-protocol). Charge the reply writes even on nodes never rescued.

### Gaps

No target timings or strength results. Probe frequencies precede proposed narrower gates. Fail-soft scores are bounds; verify from isolated state and record root changes before crediting rescues.

## What precedent and evidence should govern freeze?

### Takeaway

Freeze after terminal regressions, evasion parity/timing and isolated decision screens. Require fresh paired timed evidence for selective changes.

### Cited Findings

- [Thomsen’s λ-search, ICGA abstract](https://icga.org/icga/journal/contents/content23-4.htm#LAMBDA-SEARCH) organizes threats and defenses via passes; its binary-tree guarantee presumes passing or no relevant zugzwang. Borrow the defensive question only. [David-Tabibi & Netanyahu §§3–4](https://arxiv.org/html/0808.1125#S3) verify null **fail-highs** at reduced depth, restoring depth on contradiction; Genesis used capture/recapture q and excluded bare-king-and-pawn sides in tactical suites. Neither validates sibling transfer.
- [Past trials](../../docs/TRIED_IDEAS.md#L165-L230): q move-count pruning and LMR **fail-high** depth changes inconclusive; broad post-NNUE pruning and dense-history bundles dropped. Generic pawn-threat ordering was inconclusive. Null escape plus seventh pushes won together, attribution unresolved; globally preserving quiet generation cost 8.6% throughput. [Implementation record](../../docs/TRIED_IDEAS.md#L288-L303) · [Controlled sweep](../../docs/AGENT_DISCUSSION_68K_NNUE.md#L1113-L1126)

### Inferences

On unspent positions track corrected **and introduced** WDL losses, especially advanced passers and opposite castling; queen endings’ high CPL masked tiny expected-score loss. [Oracle](../../heracles/match/style_v32_analysis/full_report.md#L110-L125) Screen individually at [90–100k fixed nodes](../../heracles/match/node_match.py#L91-L105), then promote selective survivors only with positive paired 95% lower confidence bound on fresh color-swapped MC68000 40/2, nonponder, book off. Use [cyclic timing](../../heracles/match/rr_heracles.py#L138-L164) with [mailbox `max_nodes=0`](../../heracles/mac/main_mac.c#L564-L578); stock adapter enables book, [SPRT CLI](../../heracles/match/sprt.py#L175) uses Fischer. Measure emitted bytes and whole-search cycles: ~13,056 cycles/node at 600 NPS on the [7.8336 MHz target](../../heracles/README.md#L3); [installed headroom 7,680 B](../../heracles/README.md#L114).

### Gaps

The stratified probe cannot estimate game-weighted gains or interactions. Recheck combined survivors before optimizing a frozen instruction trace.
