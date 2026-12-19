# Heracles 3.2 search replication — `be3baf4`

## Do the two terminal errors survive a clean build?

### Takeaway

**Yes. Both cold choices stalemate a won position. Correction:** the 98-halfmove control finds mate at depth **1**, even when asked for depth 2. Warming the table can hide the wrong move while leaving the score wrong. [Search termination][stop] · [Root ordering][pick]

### Cited Findings

One unmodified [host build][make] with debug symbols. Links and line numbers refer to the archive below, **not** the edited checkout. From repository root, with a fresh destination, run each [UCI probe][uci] in its own process:

```sh
git archive --prefix=hera-verify-search/ be3baf4 heracles/engine heracles/mac | tar -xf - -C /tmp/opencode
cd /tmp/opencode/hera-verify-search/heracles/engine
make CFLAGS='-O3 -Wall -Wextra -std=c99 -I. -g'
probe() { printf 'position fen %s\ngo depth %s\nquit\n' "$1" "$2" | ./heracles_uci; }
for d in 1 2; do
  probe 'k7/8/1QK5/8/8/8/8/8 w - - 99 100' "$d"
  probe 'k7/8/1QK5/8/8/8/8/8 w - - 98 100' "$d"
  probe '8/k1P5/2K5/8/8/8/8/8 w - - 0 1' "$d"
done
```

- **99:** `c6b5` 0 (24/48 cumulative nodes). **98:** `b6b7` mate 1 (46 nodes both runs). Nonroot [alpha-beta:465–481][ab] scores **every** child at 100 zero before check extension, TT or legal replies. Run 98 then 99 in one process: TT-first `b6b7` wins the tie at **0**. Reload each child as root: `c6b5` stalemate, `b6b7` checkmate (GDB `break search_go`, `finish`, `p res.score`: 0, −29000). [Root:957–962][root] · [Tie:845–856][tie]
- **99 is plausible.** I replayed `k7/8/3K4/8/8/8/3n4/3Q4 w - - 1 50`, `50.Qxd2`. Black cycles a8→b8→a7→a8 for 48 moves; White’s moves 51–97 cycle Q d2→d3→c3→c1→d1→e1→f1→e2→d2, pausing only for `74.Kc6`. Finish `98.Qb5 Ka7 99.Qb6+ Ka8`. Periods 3 and 8 plus the king switch avoid repetition. [UCI replay][uci] reached ply 100, clock 99, same result. [FEN import:284–294][fen] ignores fullmove; replace `99 1` in the [memory examples](Search%20memory.md#L53) with `99 100`.
- **Promotion:** d1 `c7c8q` +1170 (17 nodes); d2 `c7c8r` +700 (31). Also reproduced after `k7/N1P5/2K5/8/8/8/8/8 b - - 1 59 moves a8a7`. Queen covers a6, rook leaves `…Ka6`. [Unchecked quiescence (q):288–318][q] accepts [pawnless evaluation:313–319][eval] without mobility; [positive depth:899–910][store] detects stalemate. Rook is generated at root [with quiets][promo]; its omission from q’s tactical list did **not** cause this miss.

### Inferences

At `halfmove>=100 && in_check`, establish one legal evasion before drawing; otherwise return mate distance. Cover recursive checked q before TT. For nonchecking promotions against a lone king, test legal king replies before accepting a child score. Assert both score and move, plus a checking nonmate at 100. Mate ends play immediately; White can decline a prospective claim. [FIDE 5.1.1, 5.2.1, 9.3, 9.6][laws] · [Legal make][legal]

### Gaps

These checks leave general horizon stalemate, optional claims and [unchecked q after a quiet evasion][q] open. The replay establishes an ending suffix, not a start-position proof.

## What actually leaks across histories?

### Takeaway

**Correction:** twofold is a search convention and a Mac UI defect; null reaches the clock cutoff, but that alone proves no lost game. TT clock reuse demonstrably changes a root decision. [Draw predicate][rep] · [Mac][ui] · [TT][tt]

### Cited Findings

- From start `g1f3 g8f6 f3g1 f6g8`: at `search_go`, GDB `p is_repetition_or_fifty(b)` = 1; UCI d1 still plays `e2e4`. Mac [status:367–381][ui] checks mate/stalemate **first**, then displays draw on one prior match or 100 plies. [Clicks:647–674][click] suppress auto-reply after a human move; manual Go and [mailbox search:564–590][mail] remain available. Claims: third occurrence/50 moves each; automatic: fifth/75. [FIDE 9.2–9.6][laws]
- `6kr/8/8/8/8/8/8/RK6 w - - 98 100`, `go depth 4`, GDB `break make_null_move if b->halfmove==99`: after `b1c1`, [null:1000–1032][null] writes synthetic history, reaches 100, [child returns 0][ab], meeting [β=0][nmp]. Undo restores clock and ply. A real quiet claim is available here too. [FIDE 9.3][laws]
- In **one** `./heracles_uci` session run `position fen …`, `go depth 1` for `7k/8/8/8/8/8/5Q2/4K3 w - - 99 100`, then `6k1/8/8/8/8/8/5Q2/4K3 b - - 0 60`. Second result `g8h8` 0; inserting `ucinewgame`, clearing **only** TT at second `search_go`, or priming at clock 0 gives `g8g7` −1110. [Stored root zero][store] cuts [q at clock 1][q]. Also confirmed [memory’s](Search%20memory.md#L53) direct AB 0 vs 1140 (fail-high, not exact).

### Inferences

Separate game claims from cycle avoidance; bound history by available entries and last null, isolate synthetic clock advances, and restrict incompatible TT entries to validated moves, including [pruning substitution:526–532][subst]. [History:1034–1052][rep] can form before-array pointers even without dereferencing them.

### Gaps

Mac behavior is source inspection. No demonstrated null-induced root error.

## Do the pruning and evasion arguments hold?

### Takeaway

**Yes, with narrower reach.** Distinguish incoming depth `D` from post-IIR `d`. [Null/IIR:550–583][nmp]

### Cited Findings

- [Base reductions:48–55][limits] force `nd=0` for D3–6. Null clears `child_best`; [q][q] never writes it. [AB completion][store] can supply a destination only from D≥7, hence d≥6. No overlap with d≤4 quiet pruning. Mate warning, seventh pushes and deeper ordering/LMR remain possible. [Loop:765–830][loop]
- [Before generation:601–690][pick], at most TT/K0/K1/counter count as [tried quiets:887–889][count]. LMP can bind there only d1 or non-improving d2. **Correction to ticket coverage:** K0/K1 cannot hit LMP; counter only non-improving d1 after three. Futility can catch all three. [Limits][limits] · [Discard][loop]

### Inferences

At fixed scout α, generated-tail futility needs the legal/non-losing-mate guard to become true **after** the early gate; otherwise only specials survive. Null eligibility plus futility requires TT lifting `eval` above static. [Gates][nmp] · [Stages][pick]

Only in check, on intact occupancy [find one attacker][checker]; bypass king/EP, retain captures of it and strict same-[ray][step] slider blocks including promotions. Fall back if absent. Even double check requires neutralizing that checker; still [make for legality][legal]. Filter **after picking** at [AB:803][loop] and [checked q:387][qmake] to preserve swaps, ties and deferred-capture order. [FIDE 3.7–3.9][laws]

### Gaps

No filter implementation, parity or timing claim. Stress EP removing an off-destination checker, promotion blocks, pins and double checks.

[make]: file:///tmp/opencode/hera-verify-search/heracles/engine/Makefile#L1-L12
[uci]: file:///tmp/opencode/hera-verify-search/heracles/engine/uci.c#L211-L285
[stop]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L1072-L1078
[ab]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L465-L482
[root]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L957-L962
[tie]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L845-L856
[fen]: ../../heracles/engine/board.c#L284-L294
[q]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L270-L416
[eval]: file:///tmp/opencode/hera-verify-search/heracles/engine/eval.c#L313-L319
[store]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L899-L910
[promo]: ../../heracles/engine/movegen.c#L425-L470
[laws]: https://handbook.fide.com/chapter/E012023
[legal]: ../../heracles/engine/board.c#L900-L931
[rep]: ../../heracles/engine/board.c#L1034-L1052
[ui]: ../../heracles/mac/main_mac.c#L367-L381
[click]: ../../heracles/mac/main_mac.c#L647-L674
[mail]: ../../heracles/mac/main_mac.c#L564-L590
[tt]: ../../heracles/engine/tt.c#L90-L108
[null]: ../../heracles/engine/board.c#L1000-L1032
[nmp]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L535-L583
[subst]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L526-L532
[limits]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L40-L55
[loop]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L765-L830
[pick]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L601-L690
[count]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L887-L889
[checker]: ../../heracles/engine/board.c#L415-L463
[step]: ../../heracles/engine/board.c#L113-L137
[qmake]: file:///tmp/opencode/hera-verify-search/heracles/engine/search.c#L373-L391
