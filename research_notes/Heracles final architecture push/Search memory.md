# Search memory, transpositions and board state — Heracles 3.2
> **Erratum — clean 3.2:** Use `99 100` for the clock witnesses ([search replication](Search%20replication.md)); the feature rank is exactly 32, and a second same-stride xorshift seed is insufficient ([hash replication](Hash%20replication.md)).
## What earns its RAM at 40/2?

### Takeaway

**Trade some search-table capacity for verified identities and a second way in the static-evaluation cache.** In a fixed trace, even quadrupling direct-mapped eval capacity recovered fewer hits than doubling it with associativity. Conversely, a cold search filled only ~5% of the transposition table (TT). Preserve cross-turn search information: its usefulness varied enormously with the played line. [Measurements below](#trace-method-and-results)

### Cited findings

- At 7,833,600 Hz and the published 598-node/s short bench, budget ~13,100 nominal clocks per **reported** node (~108k counts in 180 s, not a fixed allocation). A word `MOVE` into Dn costs 8 clocks indirect, 12 displaced, 14 indexed, excluding contention; table addressing and branches matter. Even the both-skipped path through 48 NNUE pairs costs `48×(12+10+4+10+8)=2,112` nominal clocks before setup/loops. One ordinary two-perspective quiet update moves 48 longs each of source, subtract, add and destination: 384 data words, another 96 for capture. Cache hits avoid the output, but can defer accumulator work to descendants. [README:3–5,74–78](../../heracles/README.md#L3) · [Motorola tables 8-2 through 8-9](https://datasheets.chipdb.org/Motorola/68000/mc68000_userman.pdf#page=118) · [m68k_hot.S:1200–1267](../../heracles/mac/m68k_hot.S#L1200), [1644–1776](../../heracles/mac/m68k_hot.S#L1644) · [nnue.c:524–588](../../heracles/engine/nnue.c#L524)
- Mac reserves 48 KiB extra stack, tries 2048/1024/512/256/128 KiB TT with `FreeMem > size+192 KiB` and successful `NewPtr`, then 32 KiB fallback. That margin is not spending money. Only 7,680 B free on the shipped disk. Important arrays **besides TT**: 256 KiB eval, 192 KiB LUT, **72 KiB** L0 (`12×64×24×4`, not README:85's 55), 68×208 B accumulators, 64 KiB move/score buffers, three 16 KiB history/counter arrays, 16 KiB piece-square keys, 24 KiB KPK, 35,700 B static book arrays even OFF. [main_mac.c:709–775](../../heracles/mac/main_mac.c#L709) · [README:85,114](../../heracles/README.md#L114) · [nnue_config.h:5–12](../../heracles/engine/nnue_config.h#L5), [nnue.c:38–63](../../heracles/engine/nnue.c#L38), [nnue.h:10–29](../../heracles/engine/nnue.h#L10) · [search.c:20–43](../../heracles/engine/search.c#L20) · [board.h:8–61](../../heracles/engine/board.h#L8) · [kpk_data.h:7](../../heracles/engine/kpk_data.h#L7) · [book.c:8–10](../../heracles/engine/book.c#L8), [book_data.h:7](../../heracles/engine/book_data.h#L7)
- TT: 131,072 two-way sets, 8 B/way (lock, HMove, mate-normalized score, depth, flag/6-bit generation). Generation advances per search, not iteration. No probe expiry/refresh; eviction prefers noncurrent then shallower, age wraps after 64. Same-key old scores can be overwritten at any depth. Even protected current-age scores can have their move changed. Non-root non-PV depth-qualified bounds cut; **even shallow** scores can modify pruning eval. Missing move at depth ≥4 reduces depth. Completed descendants survive aborts; unfinished parents unwind before store. No persistent root frontier; partial best can be salvaged, ponder output is just a lookup. [tt.h:6–50](../../heracles/engine/tt.h#L6) · [tt.c:80–148](../../heracles/engine/tt.c#L80) · [search.c:472–600](../../heracles/engine/search.c#L472), [848–927](../../heracles/engine/search.c#L848), [1046–1090](../../heracles/engine/search.c#L1046), [1147–1173](../../heracles/engine/search.c#L1147)
- Across turns: quiet history `>>=2`, killers cleared (also child slots per parent), capture history, countermoves, last score and TT retained; NNUE root refreshed. New game clears search state and TT, **not** one-time initialized eval. `SET_FEN` resets board history, not caches; `PLAY_MOVE` extends it. Use mailbox `max_nodes=0` for timed book-OFF, not the anchor adapter’s `0xffffffff`. [search.c:105–113](../../heracles/engine/search.c#L105), [1000–1037](../../heracles/engine/search.c#L1000) · [eval.c:66–87](../../heracles/engine/eval.c#L66) · [main_mac.c:496–581](../../heracles/mac/main_mac.c#L496) · [rr_heracles.py:160–173](../../heracles/match/rr_heracles.py#L160)
- The 0x88 board already separates 456 B of guarded squares, piece lists, reverse indices and scalar state from 3,072 B of path history. Copying just that prefix once per edge would transfer 456 data words read+write, versus a 20 B Undo plus sparse mutations. Assembly hardcodes offsets and the history bound. Keep one mutable board; a retained node needs a move/key, not an accumulator snapshot (10k×208 B nearly consumes the TT). [board.c:689–705](../../heracles/engine/board.c#L689) · [m68k_hot.S:2196–2208](../../heracles/mac/m68k_hot.S#L2196) · [nnue.h:10–29](../../heracles/engine/nnue.h#L10)

#### Trace method and results

Own one-thread host check in `/tmp/opencode/hera-state`, working tree at `be3baf4` with local changes (SHA256 prefixes search.c `85e2f1c072`, eval.c `c1d3659f8b`). Copied C/headers, instrumented unity harness, `gcc -std=c99 -O2 -fno-strict-aliasing`; 1.55 s compile, 1.08 s run. **Cold:** first five [uci.c:105–109](../../heracles/engine/uci.c#L105) in reverse, clear TT/search/eval each. **Warm:** continue from searched startpos; fixed `1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7 6.Re1 b5 7.Bb3 d6 8.c3 O-O`, search White after each Black move regardless of answers. `tt_init(2<<20)`, zero limits except `max_nodes=100000`, no book/clock; 100,032 actual each (64-count polling). AB→q counts twice: 93,823/158,206 depth handoffs plus 5,195/8,951 razors. [search.c:154–175](../../heracles/engine/search.c#L154), [275–307](../../heracles/engine/search.c#L275), [472–506](../../heracles/engine/search.c#L472)

| Aggregate, excluding final ponder probe | Cold 5 | Warm 8 |
|---|---:|---:|
| AB / q TT probes | 244,065 / 162,163 | 386,822 / 255,213 |
| Hits / cutoff-compatible returns | 60,362 / 24,393 | 88,979 / 37,679 |
| Older hits / returns | 0 / 0 | 27,312 / 15,836 |
| Stores / full-set replacements / both current | 95,253 / 135 / 135 | 160,609 / 14,302 / 340 |
| Miss but position previously stored / returns lost in 1 MiB shadow | 15 / 20 | 266 / 418 |
| Eval probes / actual hits | 342,500 / 116,688 | 567,810 / 155,859 |
| Identity-checked direct hits, 64K / 128K / 256K slots | 116,686 / 123,334 / 126,935 | 155,836 / 170,002 / 178,968 |
| 64K sets ×2 LRU / unlimited hits | 129,188 / 130,653 | 180,491 / 189,503 |

Reproduction: shadow [tt.c:90–148](../../heracles/engine/tt.c#L90) stores with mask 65535, compare depth/flag/window at original probes; keep unbounded ever-stored set. At [eval.c:349–369](../../heracles/engine/eval.c#L349) feed every probe to low-bit direct and per-set move-to-front shadows. Identity = FNV-1a64 over 64 squares, side, rights, EP; save board snapshots for mismatches. Cold mean occupancy TT 13,756/262,144 and eval 31,065/65,536; final warm 119,654 and 65,421. Older returns ranged 42–3,702/turn; 12,569 immediately previous generation.

### Inferences

Few current victims or subsequent misses undermine elaborate eviction scoring. [Breuker, Uiterwijk & van den Herik 1996, pp.175–178](https://pure.uvt.nl/ws/portalfiles/portal/1216990/Replace_ICCA_newsletter_vol_19_no_3.pdf) favored newest + largest subtree across 94 middlegames/112 endings, but held positions, not bytes, constant; differences shrank with capacity and cost-vs-depth advantage faded in endings. [Marsland 1983, pp.764–765](https://www.ijcai.org/Proceedings/83-2/Papers/040.pdf) saved width×depth refutations, especially with an overcommitted 8,192-entry TT. Here a missing reply often means **never stored**, not evicted. A 24-byte graph record per reported count alone would exceed the combined 2.25 MiB; budget against actual reusable states.

### Gaps

Fixed-trace opportunity, not changed-tree savings. The smaller TT retains legacy locks; only 24 warm lost returns requested depth ≥3, potentially expensive. One opening, no long saturated ending, no guest timing or measured heap slack.

## Which identities and bounds are unsafe?

### Takeaway

**The “48-bit” key has at most 32 independent bits.** A separate, reproducible draw-bound error survives even perfect board keys.

### Cited findings

- Every key component is `(x,low16(T(x)))` for the next xorshift32 step T. XOR/shift is GF(2)-linear, so `hash_hi=low16(T(hash))` for **every** position (asserted on 1,048,263 probes). Row-reduce the 32 columns `(lowN(1<<i), low16(T(1<<i)) & mask)`: TT N=17, mask=ffff rank 32; eval N=16, mask=fffe (`|1` sentinel) rank 31, kernel `0x20010000`. Conditional TT lock only 15 bits: two occupied ways ≈2/32768 unrelated matches under uniformity, not a prediction for dependent searches. Random independent table assumptions matter: [Pătraşcu & Thorup, §1](https://arxiv.org/pdf/1011.5200#page=2). [board.c:60–69,139–159](../../heracles/engine/board.c#L60) · [m68k_hot.S:1348–1365](../../heracles/mac/m68k_hot.S#L1348)
- [Trace](#trace-method-and-results): 1+9 false TT hits, 1+5 cutoff-compatible; 2+21 false eval hits, including repeats. Reproduce with unmodified C `eval_position` on `8/1K6/2Pp4/1r6/8/5R2/4P1k1/8 w - - 0 1` then `1R6/8/K2p4/1p5r/4k3/8/6P1/8 b - - 0 1`: both `1b327239:68e3`, scores **366,366**; clear eval before second → **130**. Same pair produced a q TT cutoff. [eval.c:326–369](../../heracles/engine/eval.c#L326)
- History = 512×6 B; one prior match from ply−4 by twos suffices, also used by Mac UI. Writes cease at 512; FEN imports clock but no past, exports `0 1`; guard negative index/pointer formation with short imported histories. EP considers adjacency, not pinned legality. Null increments clock and records synthetic history. AB tests draws before mate generation; q probes first and only checks repetition in check (AB handoff already checked, recursive quiet evasions need attention). [board.c:263–294](../../heracles/engine/board.c#L263), [337–346](../../heracles/engine/board.c#L337), [1000–1052](../../heracles/engine/board.c#L1000) · [m68k_hot.S:2196–2208](../../heracles/mac/m68k_hot.S#L2196) · [main_mac.c:367–381](../../heracles/mac/main_mac.c#L367) · [FIDE arts.5,9](https://handbook.fide.com/chapter/E012023)
- Tiny unity-C witness: `search_go` depth 1 on `7k/8/8/8/8/8/5Q2/4K3 w - - 99 1` stores root 0; reload clock 0, `alphabeta(&b,1,0,1,1,1,0)` returns **0** vs **1140** after `tt_clear()` (fail-high, not exact). Separately cold depth 1 `7k/8/5KQ1/8/8/8/8/8 w - - 99 1` gives `f6e5 0`, clock 0 `g6g7 28999`: quiet mate mis-scored at 100. [search.c:476–515](../../heracles/engine/search.c#L476), [916–927](../../heracles/engine/search.c#L916)

### Inferences

Before variants, retain low stream/stride, fill high words at boot from a distinct nonlinear feature-index mixer; no hot-path bytes. Mixing the **final** low key cannot separate identical lows. Compute legacy book nibble from T(low) in probe/export or regenerate together. Verify full feature-table rank, witnesses, incremental vs rebuilt keys including castle/EP/promotion/null. This alone improves repetition identity but leaves eval’s 15-bit tag and a 16-bit TT tag; actually compare remaining bits on candidate hits **and stores**. [book.c:147–176](../../heracles/engine/book.c#L147) · [uci.c:165–180](../../heracles/engine/uci.c#L165)

Separate game claims from search cycles; bound scans by available history and last null, compact at roots before overflow, resolve mate first. Validate draw context **before** score cutoff and pruning substitution; incompatible entries supply validated moves only. Host reference compares clock, ordered reversible suffix, game/search boundary and null status. Suppressing drawn leaves alone misses draw-last; [Kishimoto & Müller 2004, pp.645–649](https://cdn.aaai.org/AAAI/2004/AAAI04-102.pdf) verify proofs on different paths in Go/checkers, assuming retained proofs, not arbitrary selective bounds.

### Gaps

11,618/62,072 returns had different clocks on matching boards; 19,089 differed by clock or ordered prior-hash fingerprint. Exposure, not error count. Strict context matching could sacrifice substantial reuse; measure against the reference, especially reset moves and repeated checks. [Trace](#trace-method-and-results)

## What should enter the pre-superoptimization campaign?

### Takeaway

After identity/terminal controls, test **eval allocation**, **local tactical replay**, then **previous-turn protection**, separately. Freeze layouts only after guest-cycle comparisons.

### Cited findings

The picker generates all tacticals after TT, before two quiet killers/countermove. Q stores lower/exact selectively, not exhausted fail-lows. NMP clears `child_best` but only regular AB completion populates it. [search.c:326–426](../../heracles/engine/search.c#L326), [577–666](../../heracles/engine/search.c#L577), [916–927](../../heracles/engine/search.c#L916) · [prior bundled trials](../../docs/TRIED_IDEAS.md#L188)

### Inferences

1. **Repartition the existing 2,304 KiB.** TT 65,536×2×12 B = 1,536 KiB: existing 8 B plus upper half of low hash and context word, side arrays to retain 16-byte bucket addressing. Eval 65,536×2×6 B = 768 KiB: remaining 32 key bits and score, `SCORE_NONE` invalid; way-1 hit swaps, miss demotes front. Use existing 256 KiB plus slices of the same heap block; update both C/asm, clear and fallback paths. Start with clock + null/unsafe flags; strict control permits bounds only on verified matching paths or both reset, otherwise move-only. A short path checksum is probabilistic. Compare equal-byte 128K direct, size-only TT cut, verification-only and stock. [Trace](#trace-method-and-results) predicts **2,500/3,081** extra hits per 100k cold/warm. Gate: added cycles/probe including TT losses <0.0365/0.0434 × measured marginal miss cost (146/174 clocks if 4,000); count deferred sync.
2. **Parent-local capture refutation**, 64×2 B. Clear next slot on parent entry; remember last explicit tactical beta-cut HMove at this ply, including q. On non-PV unchecked AB with no TT move, try before generation under existing pseudo-legality, good-capture SEE and legal make; exclude underpromotions absent from tactical stage. Skip duplicate only if tried; preserve bad-capture fallback, history and IIR. [Trace](#trace-method-and-results): 64,389 offers, 30,693 pseudo-valid, 20,438 matched eventual cutoff, **19,894 already first**. Prize is generation/scoring, not sibling count. Gate overhead/offer below ~0.31× avoided generator cost after charging failures and writes. Compare record-only and generated-list promotion. Separately test forwarding actual q refutations to failed-null parents: only 1,085/29,463 had `child_best`; 6,148 additional depth-zero cases had q/TT candidate moves. Verify live threats; protected TT moves need not witness their score. [movegen.c:210–256](../../heracles/engine/movegen.c#L210)
3. **Protect matched prior work**, zero extra bytes. Warm shadow retained displaced deeper same-key old bounds until eviction: 622 downgrades; 694 subsequent extra compatible probes, 538 requesting depth ≥3, 583 matching sampled suffix/null context (overlap, repeated probes). Test previous generation only, old depth ≥3 and ≥new+2, compatible context: keep whole tuple without refreshing until competitive rewrite; compare move-only retention. Gate on nonoverlapping avoided subtree cycles after strict guards. Only then compare saturated subtree-cost vs depth replacement at equal bytes. [tt.c:108–147](../../heracles/engine/tt.c#L108)

For a conservative 16-bit context control: reserve 0 for reset, `ffff` for move-only. At halfmove 1 with a known ordinary reversible predecessor and unchanged rights/EP, encode a class bit, game-vs-search bit and 12-bit from/to. Current board plus inverse move identifies the only predecessor. Reject null ancestry, unknown FEN past and longer suffixes in this control. Measure lost cutoffs before committing to fuller path storage. Neither matching clocks nor dropping zero scores protects against a draw becoming available only on the second path. [Kishimoto & Müller:645–647](https://cdn.aaai.org/AAAI/2004/AAAI04-102.pdf#page=2)

### Gaps

Defer q graph: shadow 16K×8 B direct full-key empty/single-move lists, reusable at equal/higher minimum victim, covered just 7,621/173,010 generations. Never promote delta/SEE/lazy fail-lows to universal bounds. Require held-out warm lines and endings, equal memory, fixed-depth guest ticks then equal-tick decision checks, booted TT size and disk fit before optimizing kernels. [movegen.c:318–410](../../heracles/engine/movegen.c#L318) · [eval.c:373–383](../../heracles/engine/eval.c#L373) · [Trace](#trace-method-and-results)
