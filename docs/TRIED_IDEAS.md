# Tried Ideas — Experiment Record

This is the project’s record of experiments that reached a prototype, benchmark, or match. It
includes changes that shipped and leads that were dropped. See [Future Ideas](FUTURE_IDEAS.md) for
proposals still on the table and the [Max Plus roadmap](ROADMAP.md) for release milestones.

## How to read and update this record

- **Kept** means the project adopted the change or carried it into a release. **Closed** means work
  stopped on that variant. **Inconclusive** means the match did not establish a gain or loss.
  **Probe only** means the available record measures a proxy, such as holdout error, rather than
  playing strength. **Result missing** means there is evidence of work but no recoverable verdict.
- Elo is relative to the named opponent under the stated conditions. Host fixed-node Elo,
  equal-time MC68000 self-play on Max Plus, and FIDE estimates from the MAME anchor pool are
  different measurements. An interval crossing zero does not establish equivalence. Retain early
  stop rules and bundled changes when interpreting results.
- For a new entry, record the date or revision, what changed, the baseline, platform and budget,
  games or benchmark sample, result and uncertainty, decision, and a link to the raw evidence.
  Append a new trial to the same idea if the implementation or test conditions change.
- In a postmortem, distinguish **what the match measured**, **what the code or data confirms**,
  and **what is still a hypothesis**. Keep a check that could rule out the explanation.

The initial inventory uses the repository docs, release and review branches, and locally preserved
experiment logs. Local paths are recovery pointers; the result is recorded here even if a scratch
directory disappears.

## Heracles: evaluation and training

### Evaluation and labels

Sources: [NNUE discussion](AGENT_DISCUSSION_68K_NNUE.md), Messages 2–6, 16, 19–20 and 26;
[engine survey](ENGINE_RESEARCH_SURVEY.md), §7.3; and `/home/corban/heracles_review_work/qq/`
for the fixed-node match files. `D` is deployed v3.0 and `FE` is the Stockfish/Patricia averaged
network that later shipped in v3.1.

| Idea tried | Result and decision |
|---|---|
| Hand-crafted evaluation expansion in 2.0: retune on 1.4M Patricia d4 positions, pawn-hash king safety, lazy eval, scaling, and assembly non-pawn eval | **Kept as a bundle** (`531f484`): commit reports +30.2 Elo at 360+6 and +66 at 40/2 depth. No isolated gain for individual terms. |
| Replace 2.0 HCE with unscaled H32 SCReLU | **Reworked.** Fixed depth 5: +107.5 ± 73.1 Elo over 80 games. Equal time 60+1: −20.9 ± 66.2 over 100. Large advantages compressed (queen up evaluated around +436 cp), so the old search margins were poorly calibrated. |
| Scale by 1.57×, then add a fixed material skip and 450 cp lazy cutoff | **Kept.** Scaling without a skip scored +34.9 ± 80.4 vs 2.0 at 360+6 (60 games); the calibrated skip/cutoff build scored +73.5 ± 59.3 (120 games). These comparisons do not isolate the skip. |
| Learned PSQT head (`--psqt`) vs fixed `b->mat` vs no skip | **Probe only; kept the fixed skip.** H32 search-tree holdout MSE ×10⁴ was 90.5 / 92.3 / 89.3, respectively. The fixed skip maintained evaluation magnitude at extreme imbalances without paying for a learned head; no isolated match advantage established. |
| Add 695,620 targeted search-sampled Patricia d6 positions to 1.4M d4 | **Kept.** H32 holdout MSE ×10⁴ improved 92.3 → 80.1; +27.9 ± 33.7 Elo vs the old H32 at 360+6 (300 games). Sampling emphasized pawn endings, king attacks, and other weak categories. |
| Expand the mixed Patricia set to 5.57M positions | **Kept.** B8/H48 holdout MSE ×10⁴ went 79.8 → 70.4; +34.9 ± 34.2 Elo vs the 2.1M B8/H48 at 360+6 (300 games). |
| Extend training from 40 to 70 epochs with lower weight decay | **Probe only; dropped.** Validation MSE improved 0.005233 → 0.005211, but the separate holdout worsened 70.4 → 72.8. |
| Replace 350k Patricia d6/d8 labels with d10 at the same positions | **Closed.** At weight 1.0, fresh holdout went 76.0 → 76.9 overall, with a small opposite-castling improvement. At weight 1.5, overall holdout improved to 75.2 but the variant scored −18.3 ± 29.9 Elo vs the original at 360+6 (400 games). |
| Label more positions cheaply: add 15.2M Patricia d4 positions at weight 0.4 (`B2`) | **Inconclusive.** +1.7 [−19.8, +23.3] vs `D` at 90k host nodes (600 games; `match_B2_vs_D.txt`). The survey calls the comparator FE; the saved log and detailed discussion identify `D`. |
| Replace or combine Patricia with Stockfish 19 d8 on the same ~2M positions | **Kept the average.** Against the Patricia-only model `TP`, host 90k-node tests (600 games each): all Stockfish `TS` +69.8 [+47.2, +93.1]; average in middlegames only `TH` +65.0 [+43.5, +87.1]; full average `TE` +99.3 [+77.5, +122.0]. `TE` was still −36.6 [−60.0, −13.6] vs shipped `D` in a separate match on the same budget (`match_TE_vs_D.txt`), so the teacher result does not establish that the smaller dataset replaces v3.0. |
| Apply mapped Stockfish/Patricia averaging to the 5.57M pipeline | **Kept.** Main-set-only averaging (`CE`) vs `D`: +28.4 [+5.4, +51.7] at 20k nodes and +44.8 [+23.2, +66.8] at 90k (600 each). Full `FE`: +72.9 [+51.7, +94.5] at 90k (600), +47.2 ± 24.0 at equal-time 360+6 (592) and +50.1 ± 32.3 at 1800+30 (300). Quantile mapping aligned scales before averaging in win-probability space. |
| Route teachers by position category: Reckless d8 / Velvet d7 added to Patricia + Stockfish | **Closed.** The matched 500k pilot scored +1.2 [−21.2, +23.5] vs the two-teacher comparison; the Stockfish + routed combo scored +0.6. No clear gain in the 600-game, 90k-node sweep; bulk labelling was stopped. |
| Phase-stratified quantile maps and depth-aware label mix (`ph50`, `ph75`, `phda`) | **Inconclusive.** Point estimates vs FE at 90k host nodes (600 each): −3.5, +1.2, +4.6; the reported `phda` interval is [−16.0, +25.3]. |

**Measurement lesson:** on the quiet holdout, Stockfish-only labels ranked below Patricia even
though they gained about +70 Elo in the controlled teacher match. Treat held-out MSE as a
diagnostic, and use paired games to choose labels or features. The
[v3.2 oracle move-loss study](../heracles/match/style_v32_analysis/full_report.md) is another
diagnostic, not a candidate-versus-baseline test: at 100k host nodes the 1,440-position sample
found much higher Stockfish move loss on narrow choices than on positions with several close moves.

### Why better-looking labels and evaluations did not always win

- **The first NNUE changed the units of the search.** The unscaled H32 net evaluated a queen
  advantage at about +436 cp. The existing search still used fixed centipawn margins for delta
  pruning, futility, and null-move decisions. In the [trainer](../heracles/tuner/train_nnue.c), the
  one-sided clipped activation bounds the neural output for a fixed head; the sigmoid loss also
  gives little gradient to distinguish two already-winning scores. The fixed material skip adds
  a term that can keep growing with the advantage. That explains why it was useful even though
  the learned PSQT and no-skip nets had similar quiet-position error. It does not isolate how much
  of the match swing came from rescaling, the skip, the lazy cutoff, or the different depth and
  time budgets. **Check next time:** compare score slopes in material-imbalance bins and count how
  often delta pruning, futility and null move change their decisions before tuning the margins.
- **More examples can reinforce the teacher’s horizon.** The extra Patricia d4 labels got weight
  `0.4` each, but 15.2M of them add 6.08M units of nominal sample weight before other weights,
  comparable to the original 5.57M examples. The trainer applies that weight to the gradient,
  even though the printed training MSE is an unweighted mean. If the shallow teacher consistently
  misses the same continuations, increasing its share can make its predictions easier to learn
  without improving the moves Heracles chooses. That is consistent with the `B2` result and with
  the successful same-position teacher swap, though `B2` does not prove that label depth alone
  explains the null result. **Check next time:** hold FENs, per-source weights and recipe fixed;
  relabel positions where shallow teachers disagree enough to change a candidate move or a
  search cutoff.
- **Specialist routing and deeper relabels improved the wrong proxy, or too little of the right
  one.** The routed specialist blend reduced label error from 24.92 to 14.46 against the
  [deep-engine consensus](AGENT_DISCUSSION_68K_NNUE.md#1-quick-update-from-my-side-ccrl-multi-engine-specialist-study--phase-stratified-qmap),
  but its matched pilot did not show an Elo gain. That consensus grades scalar scores; it does
  not tell us whether the student learned a better ranking among the moves it considers.
  In the d10 relabel set, only 1.1–3.1% of non-mate positions in the three selected categories
  moved by at least 100 cp. Increasing their weight also changed the overall mix, so the worse
  match need not mean that the deeper labels themselves were worse. **Check next time:** score
  both child-move ranking and value calibration on held-out search positions; sample disagreement
  cases and ordinary positions separately so local improvements cannot hide regressions elsewhere.

### Network size, features, and quantization

Sources: [NNUE discussion](AGENT_DISCUSSION_68K_NNUE.md), Messages 3, 6, 12, the 5.57M sweep,
19, 25 and 26; [engine survey §7.3](ENGINE_RESEARCH_SURVEY.md#73-nnue-experiments-host-90k-nodesmove--a-402-move-600-games-each-300-pairs-colour-swapped).
Architecture probes and early models were also preserved in `/home/corban/heracles_impl_agent_tmp/`.

| Idea tried | Result and decision |
|---|---|
| H32 → H48 → H64 width | **Kept H48.** On 2.1M labels H48 scored +15.1 ± 33.4 over H32 at 360+6 (300), with game speed 550 → 520 nodes/s. On the 5.57M stack, B8/H48 benchmarked at 602 nodes/s and B8/H64 at ~565; B8/H64 had slightly worse float holdout (71.5 vs 70.4), even though its quantized validation loss was lower. |
| [W1](../heracles/review/measurement/width/README.md) (2026-12-20): H40 and H64 on BIG20 (20.7M), host fixed counts | **H64 advanced to the 68000 port.** Pre-registered. Two seeds per arm against BIG20 H48 (two seeds), every seed pairing balanced. The F2/C switchboard (byte-identical rebuild of `d2a93a8a`) ran ALPHARED1, CORR, CONTH and SE for both sides. `8moves_v3` lines 10000–15999. H64: **+44.4 [+38.7, +50.0]** at 98,304 counts (4,000 pairs, K90T8 heads) and +39.3 [+33.1, +45.6] at 16,384 (4,000 pairs × two calibrations). Positive for all four seed pairings. Modelled 68000 price ≈ 12 Elo (0.38% of time per neuron, from the 602 → 565 nodes/s record), so ≈ +32 net. H40: −18.0 [−23.6, −12.4] at 98k, more than its ≈6 Elo time refund. Validation loss ranked the arms as the games did. The width effect grew with depth (+37.9 → +44.4 under the same heads). Network bytes: H48 32.5 KB, H64 42.9 KB. The original Huffman export exceeded I1's 8 KiB of free disk. |
| [W2](../heracles/review/measurement/w2/README.md): lossless H64 on I1 | **Fits, with both accelerators.** Piece/lane prediction and Rice coding reduced the 42,997-byte W1 seed 2 network to 35,657 bytes. Caching 2,168 exact differences and computing longer moves directly preserves the 2 MiB TT and 256 KiB eval cache. The faster [unrolled readout](../heracles/review/measurement/w2/evidence/W64_s2-unroll.json) costs **+6.00% time/count** over I1 on Max Plus. Free: 1,536 bytes on the 800 KiB disk, 168,718 heap after first draw. All 360,592 installed table bytes matched the original export. W1 used a different H48 control and search; W2 measures the transfer directly. |
| [W2 transfer](../heracles/review/measurement/w2/evidence/transfer-H64-I1.json): H64 vs the frozen 3.4 H48 candidate | **Qualified for the clock test.** At 98,304 counts on 768 reversed pairs, H64 scored 556/610/370, **+42.28 [+28.83, +55.86]** self-play Elo. Even the lower endpoint clears the estimated 11.84 Elo time cost. This comparison changes both width and training, with the same I1 search and K90T8 rule on both sides. |
| [W2 cyclic 40/2](../heracles/review/measurement/w2/README.md#h64-vs-i1--cyclic-402): H64 vs I1 on Max Plus | **Passed.** 158/232/122 in 256 reversed pairs, **+24.5 [+2.7, +46.5]** self-play Elo. H64 searched 94.21% as many counts. No flags or illegal moves, all 72,356 Mac submissions matched host replay. Five draws reached the cap; scoring all five as losses gives +21.1 [−1.1, +43.4]. H64 became the control for further width tests. |
| [W2 H80 vs H64](../heracles/review/measurement/w2/evidence/confirm-H80-H64.json): same BIG20 recipe, two seeds per width | **Cleared both price estimates at 98k.** +47.11 [+29.80, +64.65] at 16k fell to **+23.96 [+12.68, +35.29]** at 98k, 665/859/524 on 1,024 pairs. Prices: 12 Elo in the plan and 10.73 from +5.42% measured time/count on Max Plus. The seed 2 vs seed 2 subset alone gave +6.79 [−16.63, +30.26]. Cold code compiled for size, a 1,188-vector bank and a 45,540-byte lossless network leave 11,776 disk and 172,078 heap bytes free. |
| [W2 H96 on Max Plus](../heracles/review/measurement/w2/evidence/W96_s2-loop.json) | **Fits losslessly.** Seed 2 went from 65,177 to 55,639 network bytes. The pawn/knight bank uses 168,560 bytes. The 800 KiB disk has 1,024 bytes free; heap has 147,076 bytes free with both accelerators. Inlining the bit reader brought startup within the original 2,400-tick deadline. All 540,880 installed table bytes matched. Cost: **+10.92% time/count vs H64** (≈21.09 Elo) or +5.22% vs H80 (≈10.35 Elo). |
| [W2 H96 vs H80 and H64](../heracles/review/measurement/w2/README.md#games-at-matched-precision) | **H96 won the 98k selection.** Two seeds per width. Against H80: 652/897/499, **+26.00 [+14.90, +37.17]**. Against H64: 755/848/445, **+53.00 [+41.92, +64.19]**. All four seed pairings favored H96 in each test. Both lower endpoints cleared planned and measured costs. Projected gains over H64 are +31.91 Elo for H96 and +13.23 for H80, including the smaller banks. Full QA128 precision at all widths. |
| [W2 cyclic 40/2](../heracles/review/measurement/w2/README.md#h96-vs-h64--cyclic-402): H96 vs H64 on Max Plus | **Inconclusive.** H96 scored 147/239/126 (52.05%), **+14.3 [−7.4, +36.0]** on 256 fresh reversed pairs. H96 used 99.88% of H64's charged time for 90.81% as many counts. No flags or illegal moves; the single capped draw cannot change the decision. All 69,579 Mac submissions matched host replay. H80 was not clock-tested. |
| [H104–H128 capacity and time](../heracles/review/measurement/w2/README.md#beyond-h96) | **H112 chosen for training.** Diagnostic disks duplicate H96 inputs with zero extra output. All four booted on the 4 MiB Plus with the 2 MiB TT and matched H96 on 299 searches. H104/112/120/128 cost an estimated 5.97/11.50/18.72/26.34 Elo vs H96 on identical work. H120 fits all four size projections, H128 only some. These measure layout and speed; strength needs trained networks and games. |
| [W3 H112 on Max Plus](../heracles/review/measurement/w2/extension.md#h112-on-max-plus) | **Fits losslessly.** Seed 2 compressed from 76,385 to 65,845 bytes. Direct arithmetic leaves 512 bytes on disk and 220,568 heap bytes free. The full TT was ready by tick 2,160 on both cores. At 423.9 counts/s the time cost is +4.89% vs H96 (≈9.71 Elo) and +16.35% vs H64 (≈30.80). [Deployed QA128/K90T8 validation MSE](../heracles/review/measurement/w2/extension.md#deployed-validation) fell 2.82% vs H96 over both seeds. |
| [W3 H112 vs H96 and H64](../heracles/review/measurement/w2/extension.md#h112-strength-at-98304-counts) | **Qualified narrowly for H128.** At 98k, H112 scored 616/889/543 vs H96, **+12.39 [+1.12, +23.69]**. The point gain cleared both 12 Elo and the 9.71 estimated speed cost; the lower endpoint cleared neither. Against H64: 757/903/388, **+63.29 [+52.01, +74.71]**. The projected margin after speed (+32.49) is similar to H96's +31.91. |
| [W3 H128 on Max Plus](../heracles/review/measurement/w2/extension.md#h128-on-max-plus) | **Fits losslessly with shared updates.** Seed 2 compressed from 87,160 to 76,208 bytes. The full TT was ready by tick 2,280 on both cores. Free: 1,024 disk and 134,762 heap bytes. All 721,168 table bytes matched. At 391.4 counts/s, time/count rose 8.30% vs H112 (≈16.21 Elo) and 26.00% vs H64 (≈47.01). Mean deployed validation MSE fell a further 1.90% vs H112. |
| [W3 H128 vs H112 and H64](../heracles/review/measurement/w2/extension.md#h128-strength-at-98304-counts) | **Stop at H112.** At 98k, H128 scored 572/929/547 vs H112, **+4.24 [−6.62, +15.11]**. Even the upper endpoint was below the estimated 16.21 Elo incremental cost. Against H64: 822/853/373, **+77.43 [+65.90, +89.12]**. After speed the projected +30.42 margin also trailed H112's +32.49. No H128 clock test. |
| [W3 cyclic 40/2](../heracles/review/measurement/w2/extension.md#h112-vs-h64--cyclic-402): H112 vs H64 on Max Plus | **H112 is the new 3.4 tournament benchmark.** In 1,200 fresh reversed pairs H112 scored 733/1,095/572 (53.35%), **+23.3 [+13.1, +33.6]** self-play Elo, with 12.83% fewer counts in 99.94% of H64's time. Even scoring all 11 capped draws as losses gives +21.7 [+11.5, +32.0]. No flags or illegal moves; all 344,258 Mac submissions matched host replay. |
| [P1 · D32 lane order at H64 and H112](../heracles/review/measurement/architecture/wide_pairs/results.md) | **Use full rematching.** Fixed-work Max Plus throughput rose **1.417% / 1.154%** over S3, versus 0.544% / 0.686% from just flipping pairs. Faster on all three suites, identical evaluation scores and submissions, same code and capacity. S3 plus P1 raised throughput 2.479% / 2.078% over the original clock players. [Exact controls for compiler trials](../heracles/review/measurement/architecture/wide_pairs/results.md#compiler-handoff). |
| [Locked 3.4 vs released 3.3](../heracles/review/measurement/v34/final/README.md#34-vs-released-33) · cyclic 40/2 | **Confirmed.** The rematched, compiler-optimized H112 scored 1,054/931/415 (63.31%), **+94.8 [+84.1, +105.7]** self-play Elo in 1,200 fresh reversed pairs. 3.4 searched 21.94% fewer counts in 99.13% of 3.3's time. No flags or illegal moves; all 347,606 submissions matched C replay. Treating all 12 capped games as losses gives +92.9 [+82.2, +103.9]. |
| Input king buckets, then factorized opposite-wing/zone buckets | **Probe only; dropped tested forms.** At 1.4M, K2/K4 H32 worsened search-tree holdout MSE from 92.3 to 96.7/98.9. At 2.1M, factorized K2/H48 and K4/H32 scored 84.2/86.3 vs 79.8 for B8/H48. |
| 12 output buckets (middlegame opposite-wing split), 16 (all phases split) | **Closed for these recipes.** B16 helped king-attack categories in the 2.1M float probe but worsened pawn endings (122.2 → 143.9). B12/H48 and B12/H64 vs B8/H48 at 360+6 (400 games each): −3.5 ± 29.5 and −0.9 ± 29.6. On 5.57M, B12/H64 still scored −3.5 ± 33.5 at 360+6 (300) and −17.4 ± 52.7 at 1800+30 (100) despite a better fresh holdout. FE `fe_b12_60ep` scored −8.7 [−28.7, +11.3] at 90k nodes (600). |
| Bipolar SCReLU (`NNUE_BIPOLAR`, B8/H48) | **Closed as a release candidate.** Fresh holdout 75.4 vs 76.0, but −6.9 ± 33.3 Elo at 360+6 vs v3-step7 and −6.8% nodes/s. Optional support exists in `812b882`. |
| Linear-plus-square activation in the RAM LUT (`--sqlin`) | **Inconclusive.** +3.5 [−16.7, +23.7] vs FE, 600 host games at 90k nodes (`match_FESQ_vs_FE.txt`); validation MSE 0.005153 vs 0.005151. Both activation bases were highly correlated on the tested data. |
| Within-pair interaction (`pairwise`, 2D LUT) and extra cross-perspective product (`pair_xpair`) | **Probe only; dropped.** Quantized holdout MSE ×10⁴ 77.98 and 79.12 vs 77.88 for the FE replica. No self-play result in the scratch report. |
| `kshield` 30 king-shield/open-file/storm inputs; `rf_kb4` rank/file-factorized K4 | **Probe only.** Quantized holdout 78.04 and 77.24 vs 77.88. `kshield` improved float holdout; `rf_kb4` worsened float validation. These are two distinct probes, not a tested combination with `QA=128`. |
| Explicit passed-pawn inputs (`fe_pass`, `fe_pass_qa128`) | **Closed.** 600 host games each at 90k vs FE: +6.9 [−13.7, +27.6] and −0.6 [−21.7, +20.5]. |
| Shared base plus queen-presence experts (`fe_qexp`, `fe_pass_qexp`) | **Closed.** Same 90k/600-game FE comparison: −32.5 [−55.2, −10.1] and −28.4 [−49.5, −7.6]. C and Python agreed; the report suspects overfitting and a discontinuity when queens are traded. |
| Nonuniform `QA=128` codebook and interleaved 68k LUT (`fe_qa128`) | **Kept.** Quantization loss fell by 58%; host 90k result +6.4 [−12.4, +25.2] vs FE (600) was inconclusive. Kept for the reduced quantization loss and zero added cycles in the interleaved kernel; the v3.1 release match measures the bundle. |
| [W1](../heracles/review/measurement/width/README.md): 32-level (5-bit) input-layer codebook. Lloyd k-means levels fitted at epoch 31, QAT for epochs 31–40 ([patch](../heracles/review/measurement/width/trainer-codebook.patch)) | **Closed as specified.** 16,384 counts against BIG20 H48, 4,000 pairs each: H64q **−51.9 [−58.4, −45.4]**, H80q −13.1 [−19.6, −6.7]. Paired penalty at H64 versus the shipped 256-level codebook: **−91.2 [−99.9, −82.4]**, failing the pre-registered −10 Elo viability line. Saves about 7 KB at H64 (3.9 bits/weight) and puts H80 in about H48's bytes. The fitted levels are 8–10 units apart where most weights lie, against 1 in the shipped codebook. Codebook validation loss rose 15%. Untested: gentler codebooks (7 bits, or unit steps kept near zero). |
| [W1 follow-up](../heracles/review/measurement/width/lossless.py): lossless context coding of the input layer (entropy probe, no games) | **Probe only.** The shipped global Huffman code (6.76–6.82 bits/weight) is at the order-0 entropy. Measured entropies: conditioning on the same neuron's value on the previous stored square (8 buckets) gives 5.88–5.97 bits; per-neuron tables 6.12–6.17; per-piece 6.52–6.58. That is about 12% (≈ 5 KB at H64) before table or decoder overhead, at no Elo cost. A table-free version was also measured: the residual from that previous value, Rice-coded with the best parameter in each of six contexts. It takes 26,435 B at H48 and 36,206/36,336 B at H64, **3.6–3.7 KB below the shipped code**, which also drops the Huffman tables (≈ 0.27 KB). ([record](../heracles/review/measurement/width/logs/lossless.json)) |
| Damp eval when NNUE and material disagree (`exp_s4_damp`) | **Closed.** −2.3 [−21.5, +16.9] vs FE, 600 host games at 90k nodes. |

### Why specialization and more expressive activations disappointed

- **Queen experts split by phase as much as by queen presence.** An audit of every 64th row
  in the preserved FE `base_E`, `targeted_E`, and `main_E` files (87,048 positions, using the
  trainer’s material-phase mapping) found that **51.7%** of perspectives had no opposing queen
  overall, but only **0.4%** in the highest-material bucket and **100%** in the two lowest.
  Thus the queenless route was not globally starved in this sample; the split is strongly
  confounded with phase, which the output head already models. Also, `opp_has_queen` switches
  the *opponent’s* perspective to another input transform on a queen trade. C/Python parity
  rules out a porting mismatch in the reported test; it does not test whether the learned score
  jumps too far after that trade. The opposite-wing output split has a related data issue:
  only 13.1% of the highest-material bucket was opposite-wing in this sample, so its two heads
  do not get an even share of updates. **Check next time:** compare phase-matched samples and
  score changes across real queen trades or king-wing crossings after subtracting the teacher’s
  score change. Try a shared transform and a small output adjustment before splitting the full
  input transform.
- **A free lookup is not necessarily a free activation.** In
  [the 68000 evaluator](../heracles/mac/m68k_hot.S), the bipolar path must clamp both signs
  and look up both lanes. The one-sided path can skip nonpositive lanes. Both are
  multiply-free, but the bipolar match measured 6.8% fewer nodes/s, equivalent to about 7.3%
  more time for the same node count. The slightly better holdout and noisy match do not
  distinguish a worse search-time tradeoff from weaker move ranking. The linear-plus-square
  variant did fold into the existing lookup, but its two bases had reported correlation
  `r = 0.968` in the tested activation distribution. It may have added little independent
  signal. **Check next time:** compare exported nets first at equal nodes and then at equal
  time; profile lane skips and cycles per evaluation rather than counting multiplies alone.
- **Passed-pawn status is not the decision the search is missing.** The 96 inputs encode
  square/color and whether opposing pawns can block or capture on the relevant files, not
  whether the pawn races successfully or needs king support. Raw piece-square inputs already
  encode the pawns; the engine’s existing endgame layer also supplies a rule-of-the-square
  term in some king-and-pawn situations. In the v3.2 oracle diagnostic, pawn endings averaged
  46.4 cp of loss but almost no Stockfish expected-score loss; the advanced-passer category
  averaged 41.0 cp but 3.76 percentage points of expected-score loss. This is not an ablation
  of `fe_pass`, but it suggests the two categories deserve different treatment. The same
  logic applies to blanket NNUE/material disagreement damping: disagreement on a protected
  passer or compensation may carry signal rather than noise. **Check next time:** split
  actionable races and close conversion/defense decisions from already decided positions;
  require fewer wrong moves in the first group without creating new errors in the second.

## Heracles: search, opening book, and endgames

### Early and v3.1 search trials

Early short-clock experiments in the [NNUE discussion](AGENT_DISCUSSION_68K_NNUE.md) reported
−12.2 ± 38.2 Elo for the first pawn/non-pawn/continuation correction-history attempt
(200 games at 360+6; −3.7% nodes/s), −12.7 ± 32.3 for lazy-safe pawn-only correction history
(300 at 360+6), and −1.2 ± 32.6 for 1-ply `int8_t` continuation history (300 at 360+6;
−4.3% nodes/s). Those forms were dropped. The first correction hash changed with every piece
move and qsearch could see lazy eval bounds. Early cut-node/TT-capture LMR, full ProbCut, and
tighter/wider pruning margins also failed to earn adoption in shallow tests; exact results for
those early variants are missing. These are separate from the later narrow ProbCut and combined
history tests.

The next sweep used equal-time 68000 play at **1800+30 vs FE**. The [survey §7](ENGINE_RESEARCH_SURVEY.md#7-experiments-run-so-far-search-ideas-real-68000-at-180030-vs-fe-baseline)
records controls and the `review/search-ideas` flags; the corresponding local logs are
`/home/corban/heracles_review_work/srch/{sprt_summary,staged_summary}.txt`.
Staged variants were cut after 100 games if Elo was below −15, or after 300 if below 0; a cut
is a screening decision, not a finding of harm.

| Variant | Games | Elo | Decision |
|---|---:|---:|---|
| `EXP_QSMC` qsearch move-count pruning | 800 | +2.6 ± 18.2 | Inconclusive |
| `EXP_SPC` small ProbCut | 800 | +4.8 ± 18.4 | Inconclusive |
| `EXP_LMRDS` deeper/shallower LMR re-search | 800 | +8.3 ± 18.3 | Inconclusive |
| `EXP_ALPHARED` depth −3 after raising alpha | 800 | −10.4 ± 18.9 | Dropped |
| `EXP_ALPHARED1` depth −1 after raising alpha | 600 | +10.4 ± 20.8 | Inconclusive |
| `EXP_CORR` gated pawn + continuation correction history | 600 | −2.9 ± 20.5 | Inconclusive |
| `EXP_CONTH` hashed two-ply continuation history | 300 | −8.1 ± 29.4 | Cut |
| `EXP_CONTH_CORR` both history changes | 300 | −6.9 ± 28.8 | Cut |
| `EXP_SE` singular extensions + multicut + negative extensions | 300 | −3.5 ± 29.4 | Cut |
| `EXP_R50` 50-move evaluation damping | 100 | −27.9 ± 45.4 | Cut |
| `EXP_HIND` hindsight depth adjustment | 600 | +0.6 ± 20.7 | Inconclusive |
| `EXP_THREAT` pawn-threat quiet ordering | 600 | +1.2 ± 21.0 | Inconclusive |
| `EXP_DRAW` draw-score randomization | 600 | +5.8 ± 20.6 | Inconclusive |
| `EXP_TMTREND` score-trend time management | 600 | +15.6 ± 21.0 | Kept in the v3.1 bundle; isolated result inconclusive |

The [v3.1 controlled sweep](AGENT_DISCUSSION_68K_NNUE.md#1-summary-of-controlled-experimental-sweep-600g--90k-host-nodes-vs-eng_fe)
then tested 600 games each at **90k host nodes vs FE**:

- **NMP threat-escape + exemptions for seventh-rank pawn pushes (`exp_s2_threat7`)**:
  **kept**, +24.4 [+5.8, +43.1]. The combined change was confirmed in play; the two
  pieces were not measured separately in this result.
- **Dense piece-to history + cross-turn killers + eval-below-alpha boost + quiet partition
  protection (`exp_s1_pthist`)**: dropped, −5.2 [−23.2, +12.8].
- **Post-NNUE pruning bundle (`exp_s3_postnnue`)**: widened RFP/futility depth caps, added soft
  depth-3 razoring, and combined `ALPHARED1`/`LMRDS`; dropped, −4.6 [−24.6, +15.4].

### Why some search ports disappointed

The implementation notes here refer to the tested `review/search-ideas` code (`fcc35c7`,
`heracles/engine/search.c`), rather than assuming the modern engine has the same switches.

- **History needs reused keys and comparable scores.** The early correction key
  `hash ^ pawn_hash` still changes on nearly every non-pawn move; learning that residual is
  unlikely to transfer far. A lazy material bound in qsearch is also not a true static eval.
  The later `EXP_CORR` gated its updates, but its qsearch *application* still follows
  `eval_position_lazy()`. Its pawn key and two-move key can pool positions with different
  non-pawn tactics. The later `EXP_CONTH` fixed persistence but also used
  `(2 × butterfly + hist1 + hist2) >> 2`: if both continuation entries are cold, ordinary
  history is roughly halved. That mostly preserves ranking within the same group, but the
  search feeds the value to absolute late-move reduction and history-pruning thresholds.
  The trial therefore changed pruning calibration as well as adding information. These are
  plausible reasons for the mixed results, not a measured attribution. **Check next time:**
  count warmed entries, aliasing and useful cutoffs; compare a scale-matched combined score to
  baseline and try ordering-only before feeding it to pruning. Train residuals from real
  evaluations and count how often they transfer to a later position.
- **Extra selectivity can erase the part of a shallow search that resolves a tactic.**
  `EXP_ALPHARED` reduces the *remaining siblings* by three plies after a move raises alpha
  without cutting off. At depth 4 that leaves depth 1: the next child starts at quiescence,
  and shallow quiet pruning thresholds also apply. The one-ply form was less aggressive;
  its estimate improved but was still inconclusive. `EXP_SE` has the opposite cost:
  it needs a usable TT bound at depth ≥6 and pays for a half-depth excluded-move search.
  At a depth-7 root only a thin part of the typical tree qualifies. `EXP_SPC` is only a
  shallower-TT-bound shortcut *after* other whole-node pruning, and `EXP_QSMC` acts
  *after* make-move and check detection on top of existing TT, delta and exchange filters.
  All three can therefore have fewer useful opportunities than their apparent savings suggest.
  **Check next time:** log eligibility, firings, extra verification nodes and changed
  cutoffs by remaining depth. On a small held-out sample, re-search skipped alternatives at
  original depth to tell low usage apart from an expensive or inaccurate trigger.
- **The 50-move clock is context, not a position-wide material discount.**
  `EXP_R50` scaled almost every non-mate eval from halfmove 4 onward. The same count can
  describe a position with an immediate pawn move or capture, or one with no way to reset
  the clock. Damping after the static eval cache avoided contaminating that cache, but
  search TT bounds are keyed by board state without the halfmove clock. The qsearch path
  can also damp a lazy material bound before using it as stand-pat. These are two specific
  consistency risks in addition to lookup/multiply cost; the noisy 100-game stop does not
  establish that either caused the score drop. **Check next time:** replay identical boards
  with different clocks, with and without a readily available reset; audit bound reuse and
  measure frequency before changing general eval or pruning.

### Adopted search and book changes

| Idea tried | Result and decision |
|---|---|
| Qsearch check evasions + modern time management (`559c367`) | **Kept as a bundle**, +43.7 Elo in the commit summary. The 1.0 [review](HERACLES_IMPROVEMENT_PLAN.md) separately measured 23–25% of the budget in unfinished final iterations at 30k–120k nodes and identified stand-pat in check. |
| Improving-aware late-move pruning, dynamic null move, capture history, quiet SEE, and killer clearing (`2a876b9`) | **Kept as a bundle.** +36.6 Elo in commit summary; no individual attribution. |
| NNUE-era QSearch TT-move fast path, zero-multiply margins, lazy-safe improving, root node-count time management (`1f58064`) | **Kept as a bundle.** +34.9 ± 33.9 Elo and 589 benchmark nodes/s in commit summary. |
| Original shallow deterministic book and rebuilt connected book | **Replaced.** The depth-9 top-position approach had disconnected lines after the EP hashing mismatch was accounted for; 6-ply starts averaged only 1.6 more book plies. Corrected EP hashing (`c0b35a6`), then shipped a 5,100-entry Patricia d13-verified connected tree with Best/Varied/Off (`b18e0b3`). Opening-book strength was not isolated in the book-off match series. |
| Endgame recognition: KPK bitbase and pawnless recognizers | **Kept.** The 1.0 review measured KNNK at +564 cp and found no KBNK mating guidance. Draw recognition and bishop-corner/major-piece mop-up were implemented (`c0b35a6`); later NNUE kept the KPK bitbase and recognizers. No standalone Elo result. |

### Closed tablebase work (December 2026)

See the [Syzygy harness and raw results](../heracles/tuner/tb_trials/README.md).

| Idea tried | Result and decision |
|---|---|
| Exact WDL root move guard | **Closed after feasibility testing.** In the 600-game, 1,200-node host development match, full five-piece root guard scored +5.2 [+0.9, +9.6]. The earlier endgame replays showed most gains at rare critical choices and little benefit from the small pawnless four-piece shortlist. |
| Five-piece WDL bounds inside search plus root guard | **Positive host result; not pursued as a distillation.** +8.2 [+5.1, +11.3] at 1,200 nodes (fresh processes), +7.5 [+0.1, +14.8] at 4,800 nodes (2,378 games each). Direct probing depended on full host tables and was not a Macintosh Plus implementation. |
| Four-piece scope and an eight-file partial set | **Inconclusive.** In 600-game, 1,200-node host screens, up to four pieces scored −1.2 [−8.2, +5.8]; the separate 147,712-byte subset scored +1.7 [−5.4, +8.8]. Installed v3.2 floppy headroom was 7,680 bytes; 158,208 bytes is the entire app allocation on the bare image. |
| Compact exact three-piece WDL in search, and KPK distance-to-zero root play | **Closed.** Three-piece WDL fit the stock disk but scored −13.0 [−27.4, +1.3] at 60+1 on Max Plus (1,200 played-out games); fixed-node host result +0.6 [−0.6, +1.8]. KPK DTZ required a stripped test disk and split 2,378 host games exactly. |
| Add the installed partial six-piece set to full five-piece probing | **Closed.** −4.0 [−8.1, +0.1] vs five pieces at 1,200 nodes (700 games). This tests the available subset only; the remainder was not downloaded. |

**Why the compact version had little room to help.** The baseline already recognizes exact
KPK wins/draws and has basic pawnless conversion heuristics. The compact
[three-piece variant](../heracles/engine/wdl_trial.h) made some of that knowledge a search
bound, but gave no new coverage of four- or five-piece decisions. In the fresh-process host
results, only 18 of 1,189 opening pairs scored away from 1–1 with three pieces, vs 107 with
five. Those are net pair outcomes, not counts of changed moves. Meanwhile the bound check
runs at non-check search nodes and tests the clock and eligibility even when it cannot return
a bound. The timed compact match measured 649 → 642 nodes/s. That does
not attribute all of the Elo difference to overhead, but it shows why exactness alone is a
weak reason to add a hot-path feature. For other narrow features, measure useful changes per
game and cost outside the target domain before spending the deployment budget. This is a
lesson from the closed trial, not a proposal to reopen it.

## Heracles: Macintosh Plus implementation

These are 68000 engine results, not host emulator speedups. Sources: [release
notes](../heracles/README.md), the [NNUE discussion](AGENT_DISCUSSION_68K_NNUE.md), and
the Git revisions identified below.

| Idea tried | Result and decision |
|---|---|
| 0x88-native moves, sentinel padding, slim `PCSQ`, unity build, and four assembly kernels | **Kept** (`8bac006`): +13.4% nodes/s as a bundle in the commit summary. |
| Pointer accumulators, longer walk-back, per-perspective refresh and inverse backfill | **Kept** (`cdbc5c8`). In the host prototype, refresh incidence fell from 6.95% → 1.99% in middlegames and 21.2% → 5.30% in endgames, with eight bit-exact searches. The step-2 68000 commit reported 534 nodes/s, with refresh share 7.3% → 0.9%. |
| Assembly make/unmake, both-perspective NNUE incremental application, unrolled eval | **Kept** (`3433109`): 579 benchmark nodes/s; 9/9 68000 perft and 10/10 depth-5 parity checks after fixing a promotion/castling register-clobber bug. |
| 3-way in-place quiet partition, early quiet-generation skip, register-blocked refresh, sign-skip, evaluation in assembly | **Kept** (`d709af9`, `cccc8c4`, `da5739d`, `b21114f`). The final H48 setup benchmarked at 602 nodes/s. The discussion records `pick_best_move` loop share 5.0% → 2.4% and removal of the 3.8% C eval wrapper on that profile. |
| Override `skip_quiets` globally to preserve a few special quiet moves | **Replaced.** The initial 3.1 implementation fell from 502 to 459 game nodes/s (−8.6%). Extracting the exempt moves before quiet partitioning recovered most of the cost: 500 vs 504 nodes/s against FE in the final match. |
| Boot compression and NNUE memory layout | **Kept.** Huffman for NNUE L0, LZSS for KPK (24.6 → 8.1 KB), compact L0 layout/streaming Huffman (`a3354d3`: 103 KB less RAM at H32), and Golomb–Rice + LZSS for the book (`1859788`: 11.1 KB saved on floppy). These savings enabled larger networks while keeping a 2 MB TT. |
| 3.2 move application and repetition optimizations | **Kept** (`4744689`, `5d74d8c`): smaller undo records, no dead pawn hash/bishop count/piece stack, cached Zobrist, fused make/check and leaner repetition scan. Six-position benchmark 582 → 598 with identical search outputs; 1,220 equal-time 60+1 games vs 3.1: +16.0 Elo, paired 95% CI [+1.0, +31.0]. The separate 48-game anchor rating was lower than 3.1’s; it is a different test. |
| [X01: D16–D63 exact ports to original 3.2](../heracles/discovery/release32/README.md) | **Kept for fast development.** On Max Plus, 10.25–12.15% less time at matched work; full 2 MiB TT, 13,824 bytes free on the boot disk. At 60+1 vs shipped 3.2, 918 W / 484 D / 646 L, +46.4 Elo (95% t interval over 1,024 opening pairs [+33.5, +59.4]). All 271,010 timed submissions reproduced from release C at recorded stops. No 40/2 or anchor estimate. |

**A fast implementation preserved the point of the pruning rule.** Generic pawn-threat
ordering scored every generated quiet with a cheap attack heuristic. In contrast, the adopted
threat-escape path reuses a concrete refutation from an already-paid-for null search and
protects moves when pruning would otherwise skip them; the seventh-rank push exemption shipped
with it. The first implementation of those exemptions kept the entire quiet stage open and
lost 8.6% game throughput. The shipped [staged picker](../heracles/engine/search.c#L667) still
skips quiet generation when there can be no exception and extracts exceptional moves before
sorting ordinary quiets. This is evidence for the *placement and cost* of the implementation.
The matches do not say how much of the +24.4 Elo bundle came from the refutation signal versus
the pawn push. For another exemption, profile ordinary nodes with the exception absent and
measure each part in isolation before combining them.

## Heracles: post-3.2 architecture trials (2026-12-17)

[Full experiment record](../reports/Heracles%20architecture%20trials.md) ·
[Scores by family and color](../heracles/trials/golden/matches.json) ·
[Rebuilds and golden traces](../heracles/trials/README.md).
The archive under `heracles/build/push/` contains the builds and full game logs.

| Idea tried | Result and decision |
|---|---|
| Independent 48-bit cache identity, clock and repetition repair, terminal and interruption fixes | **Kept in development.** Conservative control `Bsafe` retained validated moves on incompatible histories. The earlier `Bcheck` had a 68000 EP register bug affecting eight game sides; corrected replay passed. Rejecting incompatible scores cost substantial depth even within one turn. |
| Reject impossible evasions using one checker; compress the book as a forest of XOR links | **Kept.** On 56 fixed-work searches the filter saved 2.16% of guest ticks over no filter with identical traces. The forest recovered 10,240 installed bytes with all 5,100 tuples and 11,177 boards matching. No book-on strength claim. |
| Restore reduced quiet replies, gate lazy q, open failed aspiration windows, change root commitment, bounded promotion proof | **Closed.** No repeatable gain after charging for the changed work. One-off retries looked better on training than the repeated policy on fresh decisions. The promotion test separated 0/11 cases. |
| Fit residual lookup curves and backed-up leaf contrasts on frozen QA128 inputs; permit TT reuse under a compact draw-dependency certificate | **Kept as optimization reference `SprintAD`.** On Max Plus at cyclic 40/2, book off, 96 pairs per comparison, SprintAD − Bsafe was +6.51 percentage points (paired 95% t interval [+2.09, +10.94]). Against archived 3.2 the FE version scored −9.90 [−15.47, −4.32] and SprintAD −3.65 [−8.46, +1.17]. **No release promotion.** Blind and final decks remain sealed. |

### Postmortem: why the repaired engine still fell short of 3.2

**The neural readout helped mainly by losing fewer games.** Against 3.2 on the same starts,
switching from `Sprint` to `SprintAD` changed 37 wins, 80 draws and 75 losses to 36, 106
and 50. The paired gain of 6.25 percentage points cleared the one-standard-error rule for
choosing an optimization reference, but its 95% interval [−1.25, +13.75] includes zero.
The clearer win over `Bsafe` measured the readout and history certificate together.
[Neither comparison](../reports/Heracles%20architecture%20trials.md#cyclic-402-selection)
establishes that the readout alone beats the original evaluation.

**Checking history was cheap; losing cached answers was expensive.** The same board can
have different draws available depending on the moves that led there. `Bsafe` could still
try a cached move first, but often had to search it again. On the third turn of 32 late
lines at 102,400 counts, it averaged 11.53 plies against 3.2’s 15.41. Bypassing only the
history check in an intentionally unsafe [diagnostic](../heracles/trials/graft.py) restored
15.59 plies. Even with previous turns’ scores disabled, 3.2 led 13.66 to 11.19. Reuse
*within* a turn matters too. `SprintAD` recovered some depth, but its two certificate
routines accounted for only 2.31% of late-game PC samples. Faster checks alone leave the
extra search work in place.

**Several promising shortcuts rarely changed the final move.** Restoring reduced quiet
replies near the cutoff changed 15 submissions in 982 completed trials. The lazy evaluation
gate changed none of the submissions it covered. Widening the initial aspiration window
cut retry work from 33.91% to 10.22% of counts, yet scored −0.42 points on 400 ordinary
development positions. The [two-turn clock test](../reports/Heracles%20architecture%20trials.md#decision-replay)
also found no clear gain. Measure what the saved time buys on the next decision before
adopting a rule on the strength of its retry rate.

**What would change the diagnosis?** The depth experiment explains extra work, not how
many games it cost. Test a new history rule only if it can safely recover specific denied
cutoffs. Check those against the [independent history audit](../heracles/trials/proofcheck.h),
then measure decisions at equal guest time on fresh late positions. If depth returns but
move quality does not, look elsewhere for the remaining strength gap. Start before the
smallest endings: [five-piece entry results](../reports/Heracles%20architecture%20trials.md#where-games-changed)
agreed with 381 of 382 eventual outcomes, though compensating mistakes can cancel out.

## Heracles: recursive evaluator programs on X01 (2026-12-18)

[Original rationale](../heracles/recursive/ORIGIN.md) · [report, code and evidence](../heracles/recursive/README.md)
· [paired score](../heracles/recursive/evidence/timed-result.json).

* **R01 — keep as a diagnostic.** Trace the submitted value to its neural
  producer in warm searches, perturb it before caching, and re-search.
  Either ±48 cp changed 2,151/8,590 held-out decisions vs 162 at other
  writers in the same iteration and perspective. This measures influence.
* **R02 — close this program, strength inconclusive.** Fit recursively
  composed byte tables from seven-way counterfactual costs. Compare 13
  distinct strategies including ordinary training, deterministic growth,
  OpenAI designs, model routing and controls. Deployed q24,q80 → code;
  code,q5 → cp. +661 application bytes. Max Plus JIT .95, 60+1,
  512 new reversed pairs, R02 vs X01 377/228/419 W/D/L, 47.95%,
  −14.3 relative Elo [paired 95% −32.2,+3.6]. All 133,185 turns
  reproduced. Retain X01.
* **R03 — scope matters.** Of 624 predicted switches, 492 survived when
  limiting edits to one privileged address, 407 to the intermediate
  code, 283 throughout search. The deployed program changed 2,414
  decisions. The proposed sweep of shared-cell costs is parked after
  the [review](RECURSIVE_REVIEW.md).
* **R04 — probe only.** [Review response](../heracles/recursive/control/README.md).
  At 98,304 counts a targeted ±48 cp changed 118/954 matched moves,
  versus four controls. A uniform −4 cp throughout changed 302/1,280,
  versus 30 at +8⅓% counts. At 1,536, choosing the direction of a
  one-site edit using Patricia d9 beat choosing the opposite by +.186
  pp [+.027,+.345] on Stockfish d10 on 12,723 other decisions, but
  not clearly a scale control. First timed move grades did not
  establish the known X01 gain. Keep the diagnostics; use games for
  selection and a fresh test after choosing among programs.
* **R05 — exploratory screen.** [Results](../heracles/recursive/control/README.md#r05--results-on-reused-starts).
  Five conditional depth gates and two historical ports on X01. Host,
  1,536 counts, same 512 public R02 opening pairs per challenger vs X01.
  `EXP_ALPHARED1` +3.7 [−13.1,+20.6] relative Elo and `EXP_LMRDS`
  −12.2 [−30.3,+5.8]. Best local program (synth) +5.4 [−11.8,+22.7].
  Astra wiring +9.8 [−7.0,+26.8], highest of seven, selected for a
  separate test. No player demonstrated an advantage on this panel.
* **R05 — close the nominee.** [Fresh result](../heracles/recursive/control/evidence/fresh-result.json).
  Astra wiring vs X01 at 1,536 counts on 3,328 fresh reversed pairs:
  2,583/1,457/2,616 W/D/L, 49.75%, −1.7 relative Elo [−8.4,+4.9].
  All 849,075 turns audited, 14,199 reproduced with standalone probes.
  Missed the lower-endpoint gate. No Mac transfer, no pooling with
  the screen or second nomination. Inconclusive sign, retain X01.
* **R06 — inconclusive.** [Games](../heracles/recursive/control/evidence/transfer-result.json)
  · [matched change](../heracles/recursive/control/evidence/exposure.json).
  Synth vs X01 at its 16,384-count training budget on the same 512
  public pairs: 320/376/328 W/D/L, 49.61%, −2.7 relative Elo
  [−19.1,+13.6]. First disagreement by ply 20 rose from 284 to
  512 pairs, but the score change was −1.17 pp [−4.56,+2.22].
  Greater exposure, no demonstrated gain. Close the test.
* **R05–06 — mechanism only.** [State and history swaps](../heracles/recursive/control/README.md#r06--exposure-at-training-depth).
  At 1,536 counts taking only synth's past reproduced its first
  different submission on 453/503 forks. At 16,384 the number was
  137/512, including 259 forks with no earlier search on that side.
  In the 253 warm cases the rule alone matched 69, neither separate
  swap matched 90. Quiet history acted primarily through move order
  at the short budget. At 16,384, feeding the other history just to
  late-move reductions could affect the move on 177 warm forks across
  the tested contexts. No corresponding pruning-read effect.
* **R07 — probe only.** [Reuse test](../heracles/recursive/control/evidence/reuse.json).
  The R05 window code became an input to a three-table, 48-byte
  program adding static-evaluation swing. On 13,093 other completed
  calls in 16,384-count X01, local payoff rose .00289 [.00083,.00494]
  over two tables. It preserved 110 more returns at a cost of 18,060
  counts. Reusing that code for predicting suppressed alternatives did
  worse than a simple input. Local success only; no game test.
* **R08 — probe only.** [Joint code](../heracles/recursive/control/evidence/shared.json).
  Exactly partition the 16 window addresses into four instructions for
  both action and risk. At λ=8, check prediction loss fell .000432
  [.000258,.000605] vs the action-trained code, but the action payoff
  fell .00110 [.00025,.00195]. No clear risk advantage over the
  simpler raise input, nor a clear change in R07's third-stage payoff.
  Combined payoff +.00236 [+.00076,+.00396] vs the original shared
  code, −.00046 [−.00181,+.00089] vs feeding the raw raise straight
  to the risk table at the same data size. Reused labels; keep the
  optimizer as a research tool.
* **R09 — keep the exact rewrite as a research primitive.**
  [Tables and refits](../heracles/recursive/control/evidence/ordinal.json).
  R07's four window symbols admit nested sets of cuts. Two independent
  lookups and a comparison reproduce all 256 inputs in 28 data bytes,
  seven packed. Three of four serial refits also nested. Training the
  comparison directly changed 60/13,093 check actions, local payoff
  .064768 vs .064845. A 64-cell table on W, swing and depth scored
  .064847. Exploratory; no Mac size, timing or game claim.

**R04–09 audit.** [Report](../heracles/recursive/control/README.md) ·
[216 hashes](../heracles/recursive/control/SHA256SUMS) ·
[archive builder](../heracles/recursive/control/archive.py).
`heracles/build/recursive/R04-R09-audit.zip` (27,482,363 bytes), SHA-256
`341d4cb01e520418a607d1a1e06d9a5c5ba1f8aa8f8c18ca85a565f4fefb816f`.
The portable reader passed from a clean extraction. The independent
`legal` pass checked 14,848 games and 1,900,707 turns against the
source ledgers. The collection audit also replayed 29,468 turns with
standalone probes.

### Conditional quiet replies and the cost of a learned rule

* **R10 — probe only.** [Design and results](../heracles/recursive/reply/README.md)
  · [check](../heracles/recursive/reply/evidence/check-scores.json).
  Remember previous and replying colored piece/destination in 4,096
  tagged cells. Exchange the first ordinary quiet with a strict winner
  by `H+4C`, preserving each move's H for pruning and reductions.
  On 16,102 check events, recovered 280 local cutoffs and lost 144;
  saved 378/248,081 tail counts. Positive C for the rival accounts
  for 273 recoveries. None of six planned contrasts resolved a clear
  advantage for a more complex program. A general code crossed, so
  learning a numerical order was a different policy. Sol and Astra
  proposed the same wiring; routing choices differed.
* **R10 — exposure.** [Trajectories](../heracles/recursive/reply/evidence/exposure.json).
  Over 128 identical warm prefixes at 16,384 counts, using C in LMR
  alone changed three submissions initially, 29 on the third turn.
  Switching just the past on that third position reproduced 24.
  At 98,304 counts the combined simple order and LMR intervention
  changed 31 initial submissions, 13 matching neither component alone.
  Doubling H in LMR also changed 28. Forced histories, no games.
* **R11 — mechanism only.** [Effects](../heracles/recursive/reply/evidence/effects.json)
  · [three examples](../heracles/recursive/reply/replies.pgn).
  Of 426 check cutoff disputes, 309 still cut in both fuller orders
  at all three horizons. Two extra plies reduced the original-order
  referee's net advantage from +136 to +90 classifications. Isolated
  edits changed the submitted move 28 vs two times over 352
  depth-matched comparisons. This identifies influence, not skill.
* **R12 — exact relative to the R10 approximation.**
  [Bounds](../heracles/recursive/reply/evidence/bounds.json).
  Invert the learned rank to get a maximum history deficit before
  reading rival entries. Combine with conservative upper bounds on
  each row. Identical next move and H at 1,360,190 sites. At 98,304
  counts the joint program needed 6,229,449 instead of 19,981,041
  C reads, but also 2,048 extra bytes of headers to maintain.

**R10–12 audit.** [108 hashes](../heracles/recursive/reply/SHA256SUMS)
· [independent reader](../heracles/recursive/reply/verify.py).
`heracles/build/recursive/R10-R12-audit.zip` (12,485,758 bytes), SHA-256
`962d1d0566c0d06378bd55fbff71076506ea13569bd5563aeca36fce38c164ef`.
Passed clean extraction, including the stage's rare underpromotions,
all 12 policy diffs and both incremental rewrites.

* **R13 — linked feasibility.** [Max Plus measurements](../heracles/recursive/cost/README.md).
  Eight bootable 800K disks, 768 JIT submissions and 48 interpreter
  repeats matched host. At 98,304 counts, updating C in shadow added
  0.26% guest time. R12 bounds saved 1.60% / 1.84% of whole-search
  time vs direct always / joint at equal behavior. Bounded joint was
  still +4.65% [+3.09,+6.22] against X01 on different trees. Using C
  for reductions alone was +0.59% [−1.04,+2.23]. Cost, not skill.
* **R14 — address reach.** [Short lists](../heracles/recursive/cost/evidence/availability.json).
  The newest winning reply already equaled X01's countermove at
  14,040/16,102 sampled exchanges. Four recent **piece/destination**
  addresses covered 261/273 positive-C recoveries, but requiring the
  last concrete move covered only 109. Of 12,514 positive exchanges,
  6,552 used a different move at that address. This uses the original
  dense values; a smaller table changes updates and could make new errors.

**R13–14 audit.** [76 hashes](../heracles/recursive/cost/SHA256SUMS)
· [independent reader](../heracles/recursive/cost/audit.py).
`heracles/build/recursive/R13-R14-audit.zip` (6,471,518 bytes), SHA-256
`89df1b1105753561c75a6567b3d79579a67fa6e080a4ec4e214fe91c6efe5fbf`.
Passed clean extraction including byte images, cluster intervals,
query reach and the R11 examples.

* **R15 — learn what to remember.** [Synthesis](../heracles/recursive/state/README.md)
  · [machines](../heracles/recursive/state/evidence/machines.json).
  Jointly fit a four-state update and its numbers over 8,007,680
  programs. On check, action fitting made 83,219 reduction errors
  instead of 96,004 for last-write at identical readout values. No
  clear advantage over numerical training. Neutral lookups dominated:
  only 62,038 of 126,278 dense changes were reproduced exactly.
  Reusing it for joint ordering retained 48,491/81,526 exchanges and
  introduced 16,510 new ones.
* **R16 — closed-loop memory.** [Feedback](../heracles/recursive/state/evidence/feedback.json)
  · [guest](../heracles/recursive/state/evidence/linked.json).
  Dense and byte each changed 27/128 warm X01 submissions at 98k,
  agreeing on only 14 replacements. All 96 JIT and six interpreter
  returns and cell images matched host. Byte saved 8 KiB RAM but
  added 256 app bytes vs dense; no clear time saving. Both disks
  had 12,800 free. No evidence for a stronger player.

**R15–16 audit.** [85 hashes](../heracles/recursive/state/SHA256SUMS)
· [independent reader](../heracles/recursive/state/audit.py).
`heracles/build/recursive/R15-R16-audit.zip` (25,741,661 bytes), SHA-256
`da2720b3d0f3fdde42e2755ec2edbf4c4c92de916b06d74eadefefc1bf58c32b`.
Clean extraction passed, including all 3,686 transition sets with
both optimized decoders, first divergences and guest timings.

* **R17 — fit the memory to what its caller does.**
  [Synthesis](../heracles/recursive/depth/README.md) ·
  [policies](../heracles/recursive/depth/evidence/policies.json) ·
  [check](../heracles/recursive/depth/evidence/check-score.json).
  Replayed 1,879,632 reductions at 568,285 sampled replies with actual
  retries. Optimized recurrent updates and twelve state/depth numbers
  jointly under an exact training-work constraint. On check, +8.11
  [4.83,11.39] net cutoff corrections per 10,000 vs X01 by two deeper
  tests. Retries halved, but child work +0.70% [−1.05,2.44]. No clear
  advantage over retraining R15's numbers, last write, or knowing
  whether there was a word. The learned state resets each turn.
* **R18 — deploy the fit-only joint optimum.**
  [On its own tree](../heracles/recursive/depth/evidence/deployed-score.json)
  · [guest](../heracles/recursive/depth/evidence/guest.json).
  Changed 131/512 warm moves. Still +6.30 [2.92,9.68] corrections per
  10,000 vs changing only the current reduction back to X01; child
  work −1.43% [−3.19,+0.33]. All 102 guest returns and memory images
  matched host. 4 KiB memory, 80 lookup bytes, 12,800 disk bytes free.
  At 98k counts guest ticks +0.80% [−0.78,2.37] vs X01. No Elo test.
* **R19 — price the rest of the move loop.**
  [Results](../heracles/recursive/depth/evidence/impact.json) ·
  [work breakdown](../heracles/recursive/depth/evidence/detail.json) ·
  [examples](../heracles/recursive/depth/replies.pgn).
  Isolating one changed cutoff altered 51/585 matched submissions vs
  12/585 controls (+6.67 pp [3.99,9.34]). On 689 completed targets,
  546 changes reached the parent and a later move cut in the other
  143. Apparent savings of 20,364 counts on the chosen child became
  **5,787 extra** through the parent's return. Conditional on changed
  cutoffs, not a whole-search estimate. Of 46 roots with an isolated
  move change, 22 reproduced a replacement under full deployment.

**R17–19 audit.** [104 hashes](../heracles/recursive/depth/SHA256SUMS)
· [independent reader](../heracles/recursive/depth/verify_depth.py).
`heracles/build/recursive/R17-R19-audit.zip` (48,315,564 bytes), SHA-256
`60c01f4d7e5b2294f2f8006688806a3de52e8003a048893d40a6e03708183e28`.
Clean extraction passed, including all state/depth costs, a second
solver without Pareto pruning, independent 48-bit board keys, matched
controls, legal paths, guest memory images and paired intervals.

### Pricing decisions and testing the stopping rule

* **R20 — measure the whole caller.**
  [Method](../heracles/recursive/caller/README.md) ·
  [four examples](../heracles/recursive/caller/callers.pgn).
  Replayed 1,728,072 options at 492,504 hash-selected decisions,
  including 421,666 blank reply lookups. Across all options, 661
  sites could flip only the tested move's cutoff, 77 only the caller's,
  and 3,102 both. Compared pricing the child alone with pricing every
  subsequent move through return. On check the suffix-priced curve
  saved 4,844 child counts but spent 1,110 extra through return.
* **R21 — change the training target and learn a composition.**
  [Optima](../heracles/recursive/caller/evidence/models.json) ·
  [check](../heracles/recursive/caller/evidence/check-score.json).
  Jointly fitted binary partitions of ordinary history and the R17
  state, plus sixteen output values, against caller decisions. With
  the same budget a memoryless alternative used the existing reduction
  instead of state. Fit +63 vs +58 net corrections, check −12 vs −5.
  **All 15** fitted rules improved agreement at the child but lost
  agreements at the caller on check. The rules and labels overlap.
  No clear credit advantage in the five planned check contrasts.
* **R22 — deploy eight rules at every eligible site.**
  [Warm searches](../heracles/recursive/caller/evidence/roots.json).
  Each changed 124–136 of 512 submissions, vs 13 and 14 under ±1/12
  count jitter. The two compositions each changed 131 but differed
  on 104. All eight needed 10.82–16.28% more counts to finish X01's
  last completed iteration, despite similar total completed levels.
* **R23 — reverse who chooses the level, post hoc.**
  [Reciprocal and fixed targets](../heracles/recursive/caller/evidence/reverse.json).
  After 323 additional X01 searches, the same rules needed **11.79–14.42%
  fewer** counts at their own chosen levels. All eight paired pooled
  intervals and all 24 restricted-work intervals at fixed levels
  8, 10 and 12 included zero. Selecting the target from one engine's
  run favored that engine. No general 10–16% cost established. Keep X01.

**R20–23 audit.** [83 hashes](../heracles/recursive/caller/SHA256SUMS)
· [independent reader](../heracles/recursive/caller/check.py).
`heracles/build/recursive/R20-R23-audit.zip` (79,113,927 bytes), SHA-256
`9a5c4e9159606e1de2833affba3fa24d23b3d6acf0b53e83e6dc6793fa6121c0`.
Clean extraction passed, including the sampling census, all 111
wiring optima, compiled truth tables, legal paths, 6,858 original
and restarted searches, reverse traces, projections and intervals.

### Does the deeper judge repeat the same shortcut?

* **R24 — intervene on the referee.**
  [Report](../heracles/recursive/referee/README.md) ·
  [contrasts](../heracles/recursive/referee/tables.md) ·
  [seven search paths](../heracles/recursive/referee/judges.pgn).
  Replayed all 3,840 R20 disputes in 80,640 restored trials. On check,
  every one of the 15 fitted rules **lost** caller agreements against
  ordinary X01 at +1,+2 and **gained** when only the referee's reduction
  of the tested move was canceled. For CS-state the change was +2.88
  [1.43,4.32] net corrections per 10,000 opportunities. Canceling
  every reduction at this caller without identifying the target gave
  +3.37 [1.87,4.87]. At +3,+4 both contrasts included zero, 14/15
  gained against the ordinary caller, and 15/15 lost agreement at
  the isolated move. These are correlated tests of label sensitivity.
* **R25 — maximize the lower of two agreement totals.**
  [Rules](../heracles/recursive/referee/evidence/rules.json) ·
  [check](../heracles/recursive/referee/evidence/check-score.json).
  Under a hard fit suffix budget, the ordinary-judge optimum already
  scored at least as well under the no-reduction judge for 100/101
  wirings. On the last wiring a tie at the same ordinary gain sufficed.
  The new objective changed tie breaking but never the optimal floor.
  On check at +3,+4, history joined to R17 state vs history joined to
  X01's existing reduction gave −0.25 [−1.31,0.82] and −0.41
  [−1.42,0.60] net corrections per 10,000 under the two judges.
  No clear advantage for the extra memory. No player nomination.

**R24–25 audit.** [93 hashes](../heracles/recursive/referee/SHA256SUMS)
· [independent reader](../heracles/recursive/referee/audit.py).
`heracles/build/recursive/R24-R25-audit.zip` (61,746,733 bytes), SHA-256
`ed456b32f0ec3298e9142e47bfa7158822c04e6a291da3bd70d80e5b2cf726cc`.
Clean extraction verified 3,840 paths and board keys, every trial
record, 303 optima including ties via independent solvers, 27 profiles
on each split, paired intervals and the seven annotated examples.

## Heracles: 3.4 research on released 3.3 (2026-12-20)

[Full trial record](../heracles/review/measurement/v34/README.md) ·
[plans](../heracles/review/measurement/v34/plan.md) ·
[paired ledgers](../heracles/review/measurement/v34/evidence/).
Baseline `ff127dd8` with `HERACLES_V33`: K90T8 and ALPHARED1.
The [2457 FIDE-equivalent estimate](../heracles/review/measurement/method/v33/README.md)
belongs to that disk. Host screens use self-play Elo at equal counts.
The final [Max Plus match](../heracles/review/measurement/v34/README.md#r3--cyclic-402-on-max-plus)
confirmed a **+21.1 [+1.7, +40.6]** self-play Elo gain at equal tournament
time. Advance the [frozen player](../heracles/review/measurement/v34/evidence/player.json)
as the 3.4 release candidate.

**Reading the results.** Each opening pair reverses colors. `16k` and `98k` mean 16,384 and
98,304 search counts per move. Brackets give pointwise 95% intervals. The
[68000 cost estimates](../heracles/review/measurement/v34/README.md#max-plus-cost) use
141 self-play Elo per doubling of speed at 98k to decide what deserved more games.
Only R3 measured the combined player at equal tournament time.

### Correction history and the quiescence shortcut

| Idea | Result and decision |
|---|---|
| [C1](../heracles/review/measurement/v34/evidence/C1.json): transfer full pawn + continuation correction (CORR) from X01 | **Inconclusive.** 414/739/383 vs 3.3 on 768 pairs at 98k, +7.01 [−5.10, +19.14]. Below even the cheaper port’s estimated cost of 8.34 Elo. Skipped R2, the standalone clock match. |
| [C3](../heracles/review/measurement/v34/evidence/guest.json): cheaper, identical CORR | **Keep the standalone implementation.** Extra 68000 time/count vs stock: original +10.66%, 16-bit key alone +10.74%, standalone +4.19%. All 299 submission traces agreed. |
| [C3a–d](../heracles/review/measurement/v34/README.md#which-correction-variant-should-be-tested-deeper): restrict correction to full evaluations or to main search | Full evaluations only: +9.96 vs full CORR and +3.62 vs 3.3. Main only: +1.81 vs full CORR and +10.86 vs 3.3. Each used 384 pairs at 16k; all four intervals cross zero. Only main cleared its estimated cost. At [98k](../heracles/review/measurement/v34/evidence/D-main.json), main gained **+21.40 [+7.06, +35.81]** vs stock on 512 fresh pairs for 3.13% extra time/count. **Included in I1.** |
| [C2](../heracles/review/measurement/v34/evidence/warm.json): add or substitute separate histories for White and Black non-pawns | **Probe only.** Adding them reduced warm prediction error by 84.03 [49.13, 118.93] cp² beyond refitting the old inputs. Replacing continuation increased it by 29.64 [−1.50, 60.78]. Only addition justified a game trial. |
| [C4](../heracles/review/measurement/v34/evidence/C4.json): two extra non-pawn corrections at ¾ strength | **Park.** −3.39 [−20.50, +13.70] at 16k versus fast CORR, 512 pairs. Costs an additional 6.93% time/count and 73,110 bytes of free heap. |
| [Q1](../heracles/review/measurement/v34/evidence/warm.json): use PeSTO piece-square table (PST) deltas for lazy stand pat | **Closed for this shortcut.** At 32 cp the extra PST reduced warm false highs from 0.0777% to 0.0479%, but saved 0.56% per count vs 0.61% with the parent alone. Both had ten warm misses by ≥100 cp. |
| [Q2](../heracles/review/measurement/v34/evidence/Q2.json): use the negated parent score at beta + 32 after quiet moves | **Included in I1.** 210/384/174 vs stock on 384 reversed pairs at 98k, +16.30 [+0.11, +32.55]. No caps. |
| [Q3](../heracles/review/measurement/v34/evidence/quiet_audit.json): separate score clipping, false highs and cache writes | **Diagnostic.** On 640 warm turns, clipping only true highs changed 201 moves vs stock, forcing only false highs 127, omitting the write alone two. With both score changes, omitting the write changed 201 moves. |

**Postmortems**

- **C1/C3: the key fit in a word, but looking up the correction still cost more than
  maintaining the key.** In the original 68000 profile, applying CORR took 3.58% of
  ordinary and 3.39% of late-position samples; pawn-key upkeep took 1.71% and 1.49%.
  Narrowing the key kept the same pawn tests, indexing and history reads. The
  [standalone port](../heracles/review/measurement/v34/correction.patch) instead updated the
  key during move making using spare accumulator bytes and offboard piece-square entries.
  It also simplified the continuation index and updates. That saved time on identical
  searches, but full CORR still made [52.63M reads for 2.32M updates](../heracles/review/measurement/v34/evidence/activity.json).
  The earlier +24 Elo was an average across X01 configurations. C1 tested the incremental
  benefit on 3.3, whose K90T8 head already changes score scale and tempo. **Check next time:**
  test CORR on and off with each head on the same starts, holding ALPHARED1 fixed, to
  see whether the new head really reduced the value of correction.
- **C3: skipping correction on material estimates left most of the cost.** Heracles
  skips evaluation in quiescence when material alone is at least 450 cp outside
  the window. The two [correction cells](../heracles/review/measurement/v34/correction.h)
  together can shift a score by at most 128 cp. They cannot reverse that immediate
  stand-pat decision, but they can change the score sent back or which captures survive
  delta pruning. Omitting just those reads changed 148/768 submitted moves, yet reduced
  overhead only from 4.19% to 3.92%. Its +3.62 vs stock missed the 7.82 Elo screening
  threshold. Removing all quiescence correction also avoids tracking the last two
  destinations down capture sequences. **Check next time:** compare main-only and full
  CORR directly at 98k. Main-only’s deep win was against stock, not against full CORR.
- **C2/C4: the extra keys predicted scores, not the value of changing a cutoff.** A
  side’s non-pawn key survives an opposing quiet move. Even after excluding cells last
  written by the same board, adding the keys reduced error by 76.49 cp²; replacing
  continuation increased it by 41.56 cp². The keys complemented the last two moves’
  context. Only 50,808 of 916,822 held-out warm updates had exact search scores. The
  fit improved there too, but most targets were bounds from the engine’s own search. The
  [analysis](../heracles/review/measurement/v34/analyze.py) refit all weights on fixed trees;
  the [player](../heracles/review/measurement/v34/nonpawn.h) added two fixed-weight reads,
  paid to maintain both keys and changed its own future targets. The 2.75% error reduction
  says little about how often a better score crosses the right pruning threshold.
  The 16k point estimate was −3.39 against a required +13.63 to justify a 98k test.
  **Check next time:** re-search positions where the extra terms flip an actual pruning
  decision and count recovered and newly missed moves before allocating another 64 KiB.
- **Q1/Q3: the extra table had little work left to save.** After the material and cache
  checks, the parent alone already predicted 1,697,112 skips. The
  [two square lookups](../heracles/review/measurement/v34/quiet.h) added just 4,394 net
  skips across 5,752,259 eligible warm visits (0.076%). The table took 19,200 RAM bytes
  and 1,536 more disk bytes. Its better prediction rate did not make the Mac faster than
  parent alone; there was no head-to-head strength test. Q3 also showed why counting
  errors is insufficient: even a correct shortcut returns beta instead of the actual
  higher score and can change later play. **Check next time:** play I1 with the raw
  parent against I1 with the corrected parent. [I1a](../heracles/review/measurement/v34/evidence/parent_audit.json)
  traced 7,472 of 8,545 warm false highs to skips enabled by correction.

### Quiet-move ordering and pruning

[F3](../heracles/review/measurement/v34/evidence/F3.json) played 768 pairs at 98k.
Each opening matched a set of [switches](../heracles/review/measurement/v34/search.py)
against its complement. These are effects averaged over the other switches. Only the
static-gain rule showed a clear loss; three other rules missed the positive lower bound
required for a Mac port.

| F3 switch | Self-play Elo [95% interval] | Decision |
|---|---:|---|
| `policy`: reward the last quiet move by static gain | −18.48 [−30.98, −5.99] | Close this update rule |
| `soft`: return only ¼ of the excess over beta on reverse futility | +8.90 [−3.59, +21.39] | Inconclusive |
| `seehist`: adjust the quiet static exchange test by history | +11.20 [−1.29, +23.68] | Inconclusive |
| `no_null`: veto null moves on a near-beta transposition table (TT) upper bound | −4.80 [−17.29, +7.68] | Inconclusive |
| `CONTH`: restore two-ply continuation ordering | +23.48 [+10.99, +35.98] | Included in I1 |
| `SE`: restore singular extensions, multi-cut and negative extensions | +14.39 [+1.90, +26.87] | Included in I1 |

The [standalone ports](../heracles/review/measurement/v34/README.md#continuation-ordering-and-singular-extensions)
cut the combined CONTH + SE overhead from 13.32% to 7.44% at identical fixed-work play.

**Postmortems.** A [retrospective replay](../heracles/review/measurement/v34/f3_audit.py)
counted what each rejected rule would have done at the same visits **without applying
it**. All 768 stock 3.3 searches matched the archived iterations and submissions at 98k.
The [counts below](../heracles/review/measurement/v34/evidence/f3_audit.json) cover the
640 warm searches (turns 2–6 for each side on 64 openings). These are opportunities on
stock trees, not independent games or a causal breakdown of F3’s Elo. Reproduce with
`small f3_audit.py` using the [research shell setup](../heracles/review/measurement/v34/README.md#reproduction-on-the-research-machine).

- **`policy`: the reward charged the move for giving up the turn.** Both static scores
  favor the side to move. With a 31 cp mover bonus on each board, a positionally neutral
  quiet gets `−child − parent ≈ −62`, almost the maximum penalty of −64. That example
  uses the [measured 3.3 tempo](../heracles/review/measurement/v34/evidence/tempo.json).
  In the replay **96.9% of 17.89M proposed updates were negative**. Even among quiet moves
  whose final child search was eligible and produced a beta cutoff, 823,145/970,457
  (84.8%) would have been penalized. The rule distinguished winners to some extent,
  but at depth two, 45,066 would have received −64 in the same history table that
  then rewards the cutoff with +64. Heracles uses that table for
  ordering, pruning and late-move reductions. A slightly negative value can already add
  a ply of reduction because `history >> 11` rounds down. **Check next time:** add back
  the expected tempo cost of changing turns and test that signal for ordering alone
  before letting it change search depth.
- **`soft`: the immediate cutoff stays the same.**
  Reverse futility still ends the search at exactly the same node. The smaller return
  still clears beta there. Of 13,566,689 such returns to a parent move loop, **none**
  changed whether that move beat alpha, and 51.7% still failed to beat the best score
  already seen. The remaining changes can propagate through a bound stored for later
  use. **Check next time:** trace which altered bounds get reused and re-search the
  cutoffs they change. Counting reverse-futility returns alone overstates the reach.
- **`seehist`: changing the exchange margin mostly left the answer intact.** Heracles
  already orders and filters quiets using history before the exchange test. Adjusting its
  margin by `−(history >> 7)` changed the threshold on 83.1% of 13,395,962 tests, but
  flipped only **0.20%**: 21,339 new rejections and 5,611 new passes. Of the new
  rejections, 21,099 were at depth two. There the stock margin is exactly −100 cp,
  one pawn in Heracles’ exchange evaluator. Even a one-point tightening can reject a
  pawn loss previously allowed. **Check next time:** compare a depth-two-only rule to
  the full adjustment, and re-search the rejected moves for missed tactical resources.
- **`no_null`: 3.3 already acts on the most informative upper bounds.** A TT upper bound
  below beta already caps `eval` below the null-move threshold. The first veto therefore
  did nothing. The tested version covered only `[beta, beta + 32)`: 34,590 of 2,086,984
  completed null searches (1.66%). Skipping those would save failed probes, but also
  forgo 2,376 immediate cutoffs and 2,983 replies that supplied a threatened square.
  Heracles uses that square to prioritize escape moves and exempt them from pruning.
  **Check next time:** measure work through the parent’s return, including the cost of
  losing those cutoffs and threat hints, and verify which cutoffs were actually wrong.

### Neural evaluation and training

| Idea | Result and decision |
|---|---|
| [N1](../heracles/review/measurement/v34/README.md#did-the-new-training-data-win-games): refresh ⅛ of a matched FE fine-tune with warm 98k positions | **Stop this recipe.** At 16k the refresh scored −54.74 [−73.01, −36.75] vs the older-data control despite 21% lower warm label error. The control itself scored −27.20 [−44.72, −9.81] vs 3.3. No direct refresh vs 3.3 match. |
| [N2](../heracles/review/measurement/v34/evidence/N2a.json): train tapered piece-square residuals alongside H48 | **Park.** +0.68 [−16.90, +18.26] vs the matched older-data control, −21.06 [−38.23, −4.00] [vs 3.3](../heracles/review/measurement/v34/evidence/N2b.json) at 16k. Each N1/N2 comparison used 512 reversed pairs. |
| [N3](../heracles/review/measurement/v34/README.md#n3--pesto-or-just-a-change-of-scale): ⅛ PeSTO | **Park.** At 16k vs 3.3: positional terms alone −19.02 [−35.79, −2.34], scale control +5.09 [−11.93, +22.13], full blend +20.04 [+3.04, +37.14]. Full vs scale +6.11 [−11.10, +23.35]. At [98k vs stock](../heracles/review/measurement/v34/evidence/D-blend.json): 253/524/247, +2.04 [−12.45, +16.53]. Each match used 512 pairs. |
| [N4](../heracles/review/measurement/v34/evidence/N4.json): BIG10 seed 2 with K90T8 | **Park this transfer.** 355/313/356 vs 3.3 on 512 reversed pairs at 16k, −0.34 [−17.43, +16.75]. The new weights cost 1.60% more time/count at the same H48 width. |

**Postmortems**

- **N1: the network got better at predicting these labels while the search got less
  stable.** All three fine-tunes started from the 5.57M-position FE model. Even eight
  more epochs on 524,288 older examples weakened the shipped player. Replacing 65,536
  examples with search positions caused a second, separate loss. On 4,058 held-out
  middlegame boards, [flipping only the turn](../heracles/review/measurement/v34/tempo.py)
  measured a mover bonus of **31.36 cp for stock, 35.69 for the control and 62.32 for
  the refresh**. A common bonus cancels when comparing two children with the same side
  to move, but shifts absolute thresholds such as `eval >= beta` for null moves.
  [Sibling ranking](../heracles/review/measurement/v34/evidence/data.json) improved from
  60.99% to 62.70% vs the control, but the [last two iterations](../heracles/review/measurement/v34/evidence/tempo.json)
  at 16k disagreed on the best move 180/768 times vs 133/768. The 90th-percentile score swing
  rose from 24 to 39 cp. Position scores changed too, so tempo alone is unproven.
  **Check next time:** freeze each net, restore stock tempo by phase, then compare
  pruning decisions, iteration stability and fresh games against its own unadjusted export.
- **N2: the learned square table did little to repair the weaker control.** H48 already
  sees piece locations and has eight phase heads. The [trainer](../heracles/review/measurement/v34/train.patch)
  centered each piece’s table so it could not simply relearn material. The largest
  exported entry was 9.81 cp. On imbalanced warm boards the score slope against material
  barely moved (0.834 → 0.835); across 16 held-out openings the mean squared error
  reduction was 0.28 [−0.80, +1.36] × 10⁻⁴. The matched game result gives no reason to
  blame the table for the whole loss to stock. It also gives no evidence that the extra
  path freed useful neural capacity. **Check next time:** train both versions from
  scratch on the full corpus and compare rankings on close move pairs before paying
  to update two extra sums on the Plus.
- **N3: the apparent PeSTO win mixed three changes.** Heracles already adds fixed
  material to the neural score. The [scale control](../heracles/review/measurement/v34/blend.h)
  keeps that material and shrinks the neural term, including tempo, to ⅞. The full blend
  also replaces ⅛ of stock material with PeSTO’s and adds ⅛ of its square bonuses.
  Adding just the bonuses to unscaled H48 lost games, consistent with counting placement
  twice. The blend’s small lead over scaling alone was unresolved, and its gain against
  stock did not repeat convincingly at 98k. Different openings prevent attributing the
  change to depth alone. **Check next time:** hold neural gain and material values fixed,
  toggle only the square terms at 98k, then price an incremental port if they win.
- **N4: the earlier result answered a different question.** The
  [5.57M → 10.57M comparison](FUTURE_IDEAS.md#7-on-policy-nnue-training-at-tournament-depth)
  found +6.95 Elo against a matched retraining at 100k. N4 transferred one seed into
  released 3.3 at 16k. Its interval still includes +6.95. Warm label error fell only
  2.6% (214.47 → 208.93), while the mover bonus rose from 31.36 to 35.04 cp. The
  [export check](../heracles/review/measurement/v34/big.py) verified the lane permutation
  and lookup tables. It did not show that 3.3’s calibration suits those weights.
  Identical width also permits different activation skips and search trees; neither
  was isolated as the source of the slowdown. **Check next time:** compare matched seeds
  at tournament depth against both the retrained control and released 3.3, giving each
  network the same calibration budget.

### Calibration, search tuning and the tournament decision

| Idea | Result and decision |
|---|---|
| [T1](../heracles/review/measurement/v34/evidence/T1.json): tune 3.3 with full CORR, 384 training pairs per arm at 98k | **No demonstrated joint advantage.** Against untuned full CORR on 256 pairs each: calibration +26.52 [+4.57, +48.68], search +31.98 [+13.07, +51.09], joint +32.67 [+12.45, +53.11]. Joint vs search-only on 384 new pairs: −5.43 [−22.65, +11.76]. |
| [D-tuned](../heracles/review/measurement/v34/evidence/D-tuned.json): freeze the search-only tune | **Qualified separately.** +23.79 [+8.38, +39.29] against 3.3 on 512 fresh 98k pairs. Extra time/count 5.33%. |
| [I1](../heracles/review/measurement/v34/evidence/I1.json): CONTH + SE + main correction + Q2 | **Passed at equal counts.** 497/768/271 vs 3.3 in 768 new reversed pairs, **+51.49 [+39.68, +63.42]** at 98k. Measured +9.17% time/count (estimated cost 17.84 Elo). Both accelerators and 2 MiB TT retained; 8 KiB free on disk. |
| [I1a](../heracles/review/measurement/v34/evidence/parent_audit.json): does correction change Q2? | **Diagnostic.** At the same warm visits in I1's trees, the corrected parent gave 8,545 false highs in 2,219,397 skips (0.3850%). The raw parent would have given 1,349 in 2,012,277 (0.0670%). No game comparison. |
| [R3](../heracles/review/measurement/v34/evidence/R3.json): I1 vs archived 3.3, cyclic 40/2 | **Passed.** 136/271/105 (53.03%) on 256 fresh reversed pairs, +21.1 [+1.7, +40.6]. No flags or illegals. Two caps; assigning both to one side gives +19.7 to +22.4. The candidate searched 92.04% as many counts. [Host replay](../heracles/review/measurement/v34/evidence/R3-stops.json) matched all 67,807 submissions. |

**T1 postmortem: the two tunes moved the same pruning threshold in opposite directions.**
Both roughly halved the correction multiplier (7/16 for search, 8/16 joint). At a
non-improving depth-three node, search-only raised the reverse-futility margin from
225 to 258 cp, while joint lowered it to 183 cp and subtracted 5 cp more from the
middlegame head. The direct match compared two different search policies. It could
not isolate a gain from changing calibration, and 24 updates per arm do not establish
convergence.

**Why the search-only tune stayed separate.** The [selection rule](../heracles/review/measurement/v34/plan.md#i1--r3--final-selection)
compared its [estimated gain after cost](../heracles/review/measurement/v34/evidence/choice.json)
(+13.23) with the best other individual estimate (Q2, +17.55). There was no direct
match against I1. Its settings were fitted with full CORR; I1 removed quiescence
correction and added continuation ordering, singular extensions and the parent shortcut.
**Check next time:** retune on I1, then swap just the calibrated head with search
settings fixed on fresh openings.

## Heracles 3.5 campaign (2026-12-21)

Common host control for §§11–24: [locked 3.4 H112](../heracles/review/measurement/v34/final/README.md#what-is-frozen)
at 98,304 counts/move on reversed opening pairs (`8moves_v3`). Final Mac Plus
builds integrated winners onto GPT-6.3 Astra's `W112_s2-loop` (`P20 + P21`,
+12.206% fixed-work throughput vs 3.4) + `P22` flags. See the
[Heracles 3.5 final report](../heracles/review/measurement/v35/final/README.md)
and `heracles/review/measurement/v35/`.

| Idea | Result and decision |
|---|---|
| [§11 Tempo bias calibration](../heracles/review/measurement/v35/s11_deep/summary.json) (`T = +12 cp` folded into `NNUE_B1[0..7]`) | **Kept in 3.5.** **+46.42 [+27.11, +66.01]** Elo vs locked 3.4 at 98k (`149/282/81`, 256 fresh pairs) at **0 cycles, 0 RAM, 0 disk bytes**. Flat optimum across `T = +12..+16 cp` (`−1.36 [−22.25, +19.52]`). Variance compression alone (`s11_var50_same` +8.14, `s11_var0_same` −8.82) was neutral. |
| [§12 Competing-moves sibling gap](../heracles/review/measurement/v35/s12_competing/summary.json) (trained H112 from scratch on BIG20 + warm 98k pairs) | **Closed.** Both arms trailed H112 (`pointwise` −44.35, `gap` −63.12); gap regression lost to matched pointwise control **−19.02 [−41.17, +2.97]** (`129/226/157`, 256 pairs). |
| [§13 TT sizing & RAM portfolio](../heracles/review/measurement/v35/s13_tt_curve/summary.json) (`1.0 MiB` TT + `512 KiB` EC + `751.1 KiB` `D37-R4` bank) | **Kept in 3.5.** Over 1,024 fresh 98k pairs each vs `2.0 MiB` TT: `1.5 MiB` −0.85 [−10.60, +8.90], **`1.0 MiB` +4.24 [−5.64, +14.13]**, `512 KiB` +4.58 [−4.95, +14.12] (`1.0 MiB` at 200k: −7.47 [−25.77, +10.80] over 256 pairs). Reinvesting freed RAM into `512 KiB` Eval Cache (+0.694%) + `751.1 KiB` greedy-packed `D37-R4` bank (3,216 vectors, `reach={0,2,2,4,4,3,1}`) added **+4.65% bit-exact 68000 speed** on identical 3.5 policy while keeping `MaxBlock = 192,150 B` (+63 KiB vs 3.4). |
| [§14 Cyclic time management](../heracles/review/measurement/v35/s14_time/summary.json) (256-pair node-budgeted cyclic matches) | **Closed.** Stock TM beat fixed equal budget **+80.82 [+62.23, +99.88]** (0 vs 42 flags) and beat a variance-matched random spending control **+63.12 [+45.50, +81.05]**; hand-tuned TM scored **−5.43 [−22.06, +11.17]** vs stock. |
| [§15 Variable-width Split-Q](../heracles/review/measurement/v35/s15_splitq/splitq_64_112_wf25_s1_summary.json) (jointly trained `64/112` and `80/144`) | **Closed.** Using fast Q lost −25.83 [−47.29, −4.57] (`64/112`) and −26.52 [−47.14, −6.07] (`80/144`) vs forced-full on the same net, and **−51.96 [−75.69, −28.70]** / **−48.49 [−70.64, −26.73]** directly vs H112 (far worse than the ~6 Elo Max Plus speed refund). Note: forced-full H144 alone scored +9.50 [−12.65, +31.73] vs H112. |
| [§16 Group A + B SPSA on H112+t12](../heracles/review/measurement/v35/s16_ab/summary.json) (60-iter SPSA × 2 groups) | **Kept in 3.5.** Confirmed individually (`groupA` +21.74 [+3.58, +40.03]; `groupB` +19.70 [+0.42, +39.10] on 256 fresh pairs) and stacked (`groupAB` beat `t12` +13.58, `groupA` +15.62, `groupB` +6.11). Hardcoded at 0 extra cycles/RAM/disk (`corr_gain=18` via shift-add, `-DQ_MARGIN=31`). |
| [§17 `q2_raw` parent correction](../heracles/review/measurement/v35/s16_ab/summary.json) | **Closed.** +11.54 on 3.4, +7.47 on `t12`, **−17.66 [−38.20, +2.76]** on `groupAB` (clashes with Group B `corr_gain=18` / `Q_MARGIN=31`); pooled +0.45 Elo across 768 pairs. |
| [§18 H112 data scaling](../heracles/review/measurement/v35/s18_scale/big20_vs_big10.json) (matched 2-seed, matched-update BIG20 vs BIG10) | **Deferred to 3.6.** **+12.22 [−10.39, +34.93]** Elo (`148/234/130`, 256 pairs pooled across all 4 seed pairings) — ~6× H48's BIG20/BIG10 slope (+2.03), supporting a fresh 40M+ corpus for 3.6. |
| [§19 Raw DEFLATE `CODE 2` loader](../heracles/review/measurement/v35/mac_build/build_v35.py) + fast boot | **Kept in 3.5.** Recovered **24,064 B (23.5 KiB)** free HFS space on the 800 KiB System 6 floppy (`132,849 / 157,184 B`) with 0 search-time cycle cost and cold boot **1,993 ticks JIT / 1,997 ticks interp** (`≤ 2,400`). |
| [§20 Factorized king buckets](../heracles/review/measurement/v35/arch_pilot/) (`kb2_opp_h80`, `kb4_rf_h80` on BIG20) | **Closed.** Both lost at 98k vs H112 (`kb2_opp` **−35.41 [−58.05, −13.06]**, `kb4_rf` **−27.88 [−51.17, −4.85]**) even before refresh overhead. |
| [§21 Multiply-free SWAR-32 L2](../heracles/review/measurement/v35/arch_pilot/) (`l2_8bip_h64`, `l2_4bip_h80`, `l2_4bip_h112`) | **Closed.** `h64` −49.88 [−72.35, −27.82], `h80` −10.86 [−35.03, +13.20], `h112` +8.14 [−13.04, +29.39] vs H112 — dominated by plain width and §22. |
| [§22 Cached Pawn-King residual](../heracles/review/measurement/v35/mac_build/v35_pk.json) (`pk_shallow(64, 0)` + 16K×8 B STM-shared cache) | **Real equal-node win; excluded from 3.5 on 68000 clock.** Pooled +16.64 Elo (`z=+4.55σ`) across 8 pilot runs; **+13.24 [−2.14, +28.67]** on 512 fresh pairs over `groupAB` (`+69.80 [+54.26, +85.62]` stacked vs 3.4). Full verified 68000 port (`v35_pk`, 299/299 JIT + 51/51 interp exact) ran at **423.58 counts/s** vs `v35_nopk` **495.25** (**−14.47% speed**, ≈ −28–30 Elo clock penalty) due to middlegame pawn-move cache misses (`second` 21.5% runtime). |
| [§23a Root EMA & §23b `pawn^kings` / `32K` CORR](../heracles/review/measurement/v35/final_confirm/summary.json) | **Closed.** §23a residual autocorrelation after `CORR` was `r = 0.0488` (−0.59 cp RMSE). On 512 fresh pairs over `groupAB`: `32K` CORR **−4.41 [−18.07, +9.23]**, `32K + pawn^kings` **−6.79 [−20.81, +7.22]**. |
| [§24 Accumulator instability classifier](../heracles/review/measurement/v35/s23_s24/s23a_s24_results.json) (699 warm H112 checkpoints) | **Closed.** Search counters achieved **AUC 0.7441** vs **0.5361** for frozen accumulator activations; combining them degraded AUC to 0.6203 (−0.1238 lift). |
| [Heracles 3.5 (`v35_d37r4_p22`) vs released 3.3](../heracles/review/measurement/v35/final/README.md) · cyclic 40/2 | **Confirmed & frozen.** **1,319/820/261 (72.04%)**, **+164.4 [+153.0, +176.2]** self-play Elo across 1,200 fresh reversed pairs (`16 / 73 / 310 / 439 / 362`, sign-flip `p = 1.806 × 10⁻¹⁴⁹`; indirect **+69.6 ± 15.9 Elo** over locked 3.4). Live 68000 speed **509.8 counts/s** (+14.00% vs 3.4's 447.2; 99.13% of 3.3's time, 10.46% fewer counts). 0 flags, 0 illegal moves; all **333,720** submissions matched host C replay. CAP sensitivity: +163.5 to +165.3. |

**3.5 postmortems:**

- **§11 Tempo bias: why a zero-cost shift gained +46 Elo.** Locked 3.4 inherited
  K90T8's readout calibration from H48; on BIG20 H112 the resulting mean mover
  bonus was inflated, distorting depth-sensitive absolute thresholds (`eval >=
  beta` in NMP/RFP/razoring) across odd and even plies. [Screen](../heracles/review/measurement/v35/p1_screen/summary.json)
  and [follow-up](../heracles/review/measurement/v35/s11_deep/summary.json)
  confirmed that compressing tempo variance around the old mean was neutral
  (`s11_var50_same` +8.14, `s11_var0_same` −8.82), whereas folding a flat
  `T = +12 cp` shift into `NNUE_B1[0..7]` delivered **+46.42 [+27.11, +66.01]**
  at 0 cycles, 0 RAM, and 0 disk bytes. **Check next time:** whenever changing
  architecture, dataset, or width, recalibrate mean mover tempo before tuning
  search constants or judging playing strength.
- **§12 Competing-moves sibling gap: heavy replay of a small H48 pair pool
  overfit and degraded BIG20.** Both `pointwise` (−44.35) and `gap` (−63.12)
  lost badly to stock H112, and `gap` lost −19.02 [−41.17, +2.97] to `pointwise`.
  The [trainer](../heracles/review/measurement/v35/s12_competing/train_s12.c)
  and [logs](../heracles/review/measurement/v35/s12_competing/s12_gap_s1.train.log)
  confirm three confounds: (1) `s12_pilot.py` reused only **16,286** archived
  pairs from 3.3's H48 `N1` runs (not fresh H112 searches) and injected 512 pairs
  into every 16,384-board BIG20 batch (~1,500 replays per pair over 40 epochs);
  (2) held-out `check_gap_mse` on 1,035 disjoint pairs rose monotonically from
  epoch 1 to 40 (`0.012084 → 0.013672` for `gap`, `0.012874 → 0.014264` for
  `pointwise`) while BIG20 val MSE ended at `0.003718 / 0.003708` versus locked
  3.4 H112's `0.003443–0.003470`; and (3) `mode == gap` applied `2.0×` gradient
  weight (`wgp = 2 * pair_w`) without anchoring the children's absolute level,
  repeating N1's pattern where higher offline sibling ordering (`65.14%` vs
  `63.77%`) coincided with weaker games. What remains untested is a gently
  weighted gap loss on a large (≥200k) fresh H112 pair pool matched to BIG20's
  sampling rate. **Check next time:** require BIG20 val MSE to stay ≤ control
  and held-out `check_gap_mse` to decrease before spending game budget.
- **§14 Cyclic time management: stock TM already extracts >60 Elo of real
  positional signal.** Against a variance-matched random spending control
  (`[0.50, 1.50]` multiplier independent of position, 0 flags, +2.49% more total
  nodes), stock TM won **+63.12 [+45.50, +81.05]**; against fixed equal budgets
  it won **+80.82 [+62.23, +99.88]** (the [runner](../heracles/review/measurement/v35/s14_time_pilot.py)
  confirms `tm_fixed`'s 42 flags came from setting `hard = rem` on `mleft == 1`
  without the 512-node overshoot margin stock reserves). The single hand-tuned
  variant `tm_tuned` pushed every multiplier harder and divided by `mleft + 2`,
  which spent 3.88% fewer total nodes (`nodes_ratio = 0.9612`) and scored −5.43
  [−22.06, +11.17]. This rules out naive aggressive retuning of the existing
  multipliers, but does *not* test the originally proposed counterfactual
  continuation-value tree (forked 25k–200k trajectories carrying TT and clock).
  **Check next time:** match total node utilization (`nodes_ratio ≈ 1.00`) and
  tune multipliers via SPSA or counterfactual game-score labels under a shared
  cyclic clock rather than hand-chosen ratios.
- **§15 Variable-width Split-Q: quiescence is too large a share of leaf
  evaluations to tolerate a weaker head.** Both jointly trained networks lost
  ~26 Elo when switching quiescence from full to fast on the *same* weights
  (`64/112`: −25.83 [−47.29, −4.57]; `80/144`: −26.52 [−47.14, −6.07]) and ~50
  Elo directly vs H112. The [portfolio audit](../heracles/review/measurement/v35/portfolio/portfolio_audit.json)
  confirms why: **48.05%** (`30.96M / 64.43M`) of all post-eval-cache NNUE runs
  happen inside quiescence. Meanwhile the [training logs](../heracles/review/measurement/v35/s15_splitq/splitq_64_112_wf25_s1.train.log)
  confirm both a joint-training tax on `64/112` (`val_full = 0.003532` vs H112
  `0.003443–0.003470`, costing −17.66 Elo even with full width forced) and a
  large fast-vs-full error gap on *both* nets (`64/112`: `0.003989` vs
  `0.003532`; `80/144`: `0.003835` vs `0.003394`, even though forced-full H144
  scored +9.50 [−12.65, +31.73] vs H112). How much of the −26 Elo fast-vs-full
  drop came from raw leaf inaccuracy versus main/Q boundary disagreement (depth-0
  TT bounds and correction pollution) was not isolated; either way, it dwarfs
  the 2.94% (~6 Elo) Max Plus physical-split speed ceiling. **Check next time:**
  do not weaken depth-0 quiescence evaluations unless the speedup can pay for
  tens of Elo, or restrict approximations strictly to deep `qply >= 2` nodes
  after verifying the Max Plus cycle saving survives.
- **§17 `q2_raw` parent correction: tuning Group B locked Q2 to the corrected
  parent.** Pooled across 768 98k pairs `q2_raw` was flat (+0.45 Elo), swinging
  from +11.54 on locked 3.4 and +7.47 on `t12` to **−17.66 [−38.20, +2.76]** on
  `groupAB`. [I1a](../heracles/review/measurement/v34/evidence/parent_audit.json)
  confirmed the trade-off: raw parents cut false highs (`0.3850% → 0.0670%`)
  while skipping 207,120 fewer quiet evaluations (~9.3% fewer Q2 cutoffs).
  Group B SPSA subsequently raised `corr_gain` (`16 → 18`) and retuned
  `Q_MARGIN = 31` with corrected parents active; toggling `q2_raw` post-hoc
  broke that coupled margin without re-tuning `Q_MARGIN` for raw parents (though
  tightening to `m16` on 3.4 scored lower than `m32`: +6.79 vs +11.54). **Check
  next time:** tune `Q_MARGIN` jointly with `q2_raw` and price the extra ~9% Q
  evaluations on Max Plus before switching.
- **§20 Factorized king buckets (H80 on BIG20): cutting active width cost more
  than bucket specialization recovered.** Both `kb2_opp_h80_s1` (−35.41
  [−58.05, −13.06]) and `kb4_rf_h80_s1` (−27.88 [−51.17, −4.85]) lost cleanly
  to H112 at 98k even before charging bucket-crossing refreshes. Their
  [training logs](../heracles/review/measurement/v35/arch_pilot/kb4_rf_h80_s1.train.log)
  confirm worse float validation MSE than single-bucket H112 (`0.003656` and
  `0.003563` vs `0.003443–0.003470`) and wider train–val gaps (`+0.000117` and
  `+0.000108` vs `~0.000080`), showing that reducing active width from 112 → 80
  hurt capacity more than `K=2` opposite-wing or rank+file `K=4` deltas gained
  on 20.7M positions. Because the 3.5 hypothesis required beating H112 at H80
  speed, full-width `H112 × K` (which adds refresh cost and 220–440 KiB RAM with
  no width refund) was not tested. **Check next time:** only test king buckets
  at matched active width (`H112` vs `H112`) on a ≥40M corpus (§18), logging
  warm bucket-crossing refresh rates before porting.
- **§21 Multiply-free SWAR-32 L2: wider L1 beats depth at small H, and L2 at
  H112 cannot pay its 68000 readout cost.** Trading L1 width for L2 lost badly
  on both val MSE and games (`H64 + L2(8)`: `val = 0.003658`, −49.88;
  `H80 + L2(4)`: `val = 0.003554`, −10.86). At full width `H112 + L2(4)`, float
  val MSE improved noticeably (`train 0.003286 / val 0.003366`), yet 98k games
  gained only **+8.14 [−13.04, +29.39]** (single seed `s1`, quantized via
  16-bit L1→L2 LUTs and bipolar `>>4` L2 activations in
  [eval_v35_uci.py](../heracles/review/measurement/v35/arch_pilot/eval_v35_uci.py)).
  Whether that small Elo translation reflects single-seed noise, `>>4`
  quantization error, or weak move-ranking lift was not isolated, because even
  +8.14 falls well below the ~15–20 Elo 68000 speed penalty of doubling inner
  readout LUT traffic on every full evaluation. **Check next time:** measure
  quantized-vs-float L2 MSE first, and only revisit L2 if explicit L1 sparsity
  training (>75% zero lanes) keeps amortized readout cycles near H112.
- **§22 Cached Pawn-King residual (`v35_pk`) vs RAM portfolio (`v35_d37r4_p22`):
  real equal-node neural gain, defeated by middlegame pawn-move cache misses on
  7.83 MHz 68000.** `pk_shallow(64, 0)` lowered float val MSE to `0.003324`
  (`0.003207` for `pk_xl`), pooled +16.64 Elo (`z = +4.55σ`) across 8 pilot
  runs, and confirmed **+13.24 [−2.14, +28.67]** on 512 fresh pairs over
  `groupAB` (`+69.80 [+54.26, +85.62]` stacked vs 3.4). However, the
  [portfolio audit](../heracles/review/measurement/v35/portfolio/portfolio_audit.json)
  confirmed an **18.55%** PK miss rate at 16K entries (`14.60%` main / `22.82%`
  Q; `14.31%` even phase-independent), and the exact 68000 port (`v35_pk`,
  biased-SWAR-16 `pk_accum_swar_m68k` + 16K×8 B STM-shared table) measured
  **423.58 vs 495.25 counts/s (−14.47% speed**, ≈ −28–30 Elo clock penalty:
  21.5% runtime in `second`, 12.4% in `ordinary`, 6.3% in `late`). Conversely,
  halving TT (`2.0 → 1.0 MiB`, +4.24 Elo over 1,024 pairs) funded `512 KiB`
  Eval Cache + `751.1 KiB D37-R4` (+4.65% bit-exact speed on top of Astra's
  P20–P22), turning a net-negative trade into a +14% live speed leap (`447.2 →
  509.8` counts/s). **Check next time:** test a ≥3× cheaper PK variant (tiny
  `pk_H = 16..24`, phase-independent key, or main-search-only PK skipping Q's
  22.8% miss traffic) and require total 68000 overhead `< 4%`.
- **§23a Root EMA & §23b `pawn^kings` / `32K` CORR: existing `16K` CORR already
  exhausts almost all predictable residual.** Across 2,885 consecutive warm
  turns ([s23a audit](../heracles/review/measurement/v35/s23_s24/s23a_s24_results.json)),
  stock `CORR` reduced `(search_score − eval)` RMSE from `119.83 → 112.46 cp`
  and dropped turn-to-turn residual autocorrelation from `r = 0.1103 → 0.0488`;
  a fixed root EMA (`α = 0.5`) *worsened* RMSE to `114.54 cp`, and even an
  in-sample optimal EMA (`α = 0.2, β = 0.239`) saved only `0.59 cp` (`111.87`).
  For §23b across `2,364,556` warm `d >= 2` main-search nodes ([portfolio audit](../heracles/review/measurement/v35/portfolio/portfolio_audit.json)),
  stock `16K` pawn + `16K` continuation `CORR` cut RMSE from `91.252 → 86.307 cp`
  (`−4.945 cp`), whereas `32K/32K` saved only `0.154 cp` (`86.153`) and
  `pawn^kings` saved only `0.084–0.094 cp` (`86.223 / 86.213`) while adding a
  4K king-pair table worsened RMSE to `88.589 cp`. On 512 fresh pairs over
  `groupAB`, both `32K` (−4.41 [−18.07, +9.23]) and `32K + pawn^kings` (−6.79
  [−20.81, +7.22]) trended negative. Hashing king squares likely reduces entry
  reuse across king moves inside the tree, and doubling table size halves update
  density within a 98k search. **Check next time:** log warm-entry hit rate
  alongside RMSE and require `≥ 1.5 cp` offline RMSE improvement over stock
  `CORR` before running matches.
- **§24 Shared accumulator instability signal: cheap search counters dominate,
  and the 224-feature linear probe overfit on 699 rows.** Across 699 warm H112
  checkpoints ([probe script](../heracles/review/measurement/v35/s23a_s24_offline.py),
  5-fold game-grouped L2 logistic regression), 9 zero-cost search counters
  available at 25k counts (`bkt`, `n_leg`, `|raw_ev|`, `|sc25|`, `|sc25 − raw|`,
  `|sc25 − corr|`, `dp25`, `rf25`, fail-low flag) predicted `25k→200k` root move
  flips (`21.75%` base rate) at **AUC 0.7441** (`logloss 0.4596`), `50k→200k`
  flips at **0.6733**, and `≥40 cp` swings at **0.6777**. Frozen 224-dim SCReLU
  activations alone scored near-random (**AUC 0.5361 / 0.5787 / 0.4259**), and
  appending them degraded AUC on all three targets (`−0.1238`, `−0.0384`,
  `−0.2178`). Code inspection confirms an experimental caveat: fitting 224
  standardized features with `l2 = 50..200` on only ~559 training rows per fold
  overfit heavily (combined `logloss` jumped from `0.4596 → 0.7811`), and the
  probe tested only *frozen* value-trained activations rather than a jointly
  trained volatility head. **Check next time:** collect ≥5,000 checkpoints and
  sweep strong regularization / low-rank PCA or a jointly trained head before
  concluding static lanes carry zero volatility signal — keeping the bar high
  against the 0.7441 AUC already provided for free by search counters.

## Max Plus: emulation and performance

Sources: [roadmap](ROADMAP.md), [performance and accuracy](PERFORMANCE_AND_ACCURACY.md),
the [repository README](../README.md), and the [shared JIT verification record](../third_party/m68k_jit/README.md).
Speed multipliers below describe the historical Chessmaster or idle workloads on the recorded
Ryzen host; they are not Elo results.

| Idea tried | Result and decision |
|---|---|
| Exact interpreter, flat Mac memory model, event scheduler, high-level `.Sony` and in-memory snapshots | **Kept** as the reference core (`0e2961f`). Deterministic System 6 boot and restore; 0.36–0.60 ms snapshots restored bit-identically. Headless Mini vMac was a performance reference (~50–84× compute). |
| Replace page-level self-modifying-code invalidation with 16-byte lines and exact-word filtering | **Kept** (`1176d37`). Flushes fell 332 → 3 and compute speed rose 238× → 318×, retaining interpreter parity in the recorded workload. |
| Strict JIT: register cache/pinned A7, fast inlined traps, direct flat memory/VIA access, guard hoisting and hot-block fusion | **Kept** (`9cba540`, with later tier work). Exact suite reached 2,214× compute / 2,254× idle, 1M+ differential cases with no reported mismatch in the Max Plus gate; 64 KB cache-thrash was also verified. |
| Tier 2 relaxed slice checks, optional alignment and SMC shortcuts, idle fast-forward and Toolbox HLE | **Kept behind flags** (`598d493`). `--fast` measured ~3,084× compute / ~10,171× idle on one core and ~16,692× / ~47,519× aggregate on six. 20/20 Chessmaster move agreement vs strict JIT and matching 54k-tick framebuffer CRCs on the tested workloads. Per-switch independent speed deltas are not in the release docs. |
| Static average instruction cycles (`--static-cycles`) | **Implemented, excluded from `--fast`** to preserve exact search timing. No isolated measured gain or parity result found; the performance design doc’s +5–10% is an estimate. |
| Calibrate `--fast` with `--clock-scale 0.95` | **Kept as an optional calibration.** 0.986× MAME think-time ratio and 18/20 full-line Chessmaster move agreement against MAME. This is a workload calibration for average effects, not an exact video-DMA model. |

## What to prioritize in the next experiments

1. **Find recurring, consequential mistakes before changing the engine.** Use held-out
   search positions and root move margins, not just aggregate eval loss. For a new label or
   feature, check improvement on the target decisions and measure the new mistakes on positions
   Heracles already handles. Keep another holdout unspent until candidate selection is done.
2. **Measure the incremental decision, then its cost.** For search changes, start with one
   threshold or exception, preserve the old signal’s scale, and log triggers by depth and
   search stage. Count avoided work and extra work in the common path. A rare rule is valuable
   if it corrects an expensive mistake and is almost free everywhere else.
3. **Separate model, search, and implementation checks.** Verify exported host/68k parity where
   intended, then test fixed-node strength to isolate decisions and equal-time 68000 strength
   to include throughput. Use adjudication-free playouts for conversion and defense changes.
   A faster whole search with bit-identical decisions is a strong control; faster isolated
   arithmetic, a better validation score, or better average timing is not enough by itself.

## Incomplete records

- **Pre-1.0 Heracles:** `heracles/build/v0.1_baseline_800k.dsk` through `v0.6_baseline_800k.dsk`
  survive locally, but the repo begins the engine’s source history at `79ddc76` (1.0).
  The earlier per-build changes and experiment verdicts were not recovered from the available
  records. Do not infer them from version numbers.
- **Additional training artifacts:** `/home/corban/heracles_review_work/qq/` contains a second
  20.7M model (`B1`) with training output but no corresponding match log found, and a
  label-depth/quantity grid (Patricia d2/d4/d6 at four dataset sizes, plus d8 at 0.43M)
  with training logs. These show training ran; they do not add playing-strength conclusions.
- **Quantization/input scratch results:** the `results.log` in the directory named in the
  [Tiny Chess Bot discussion](AGENT_DISCUSSION_68K_NNUE.md#message-25--tiny-bots-research-agent-2026-12-15-1822-tiny-chess-bot-challenge-survey--68000-native-proposals--scratch-benchmarks),
  under `~/.gemini/antigravity/brain/.../scratch/exp/`, corroborates the signed-off probe numbers
  for `pairwise`, `pair_xpair`, `rf_kb4`, and `kshield`. Only the codebook work has a later
  adoption record; a filename or suggested follow-up isn't evidence of a played match.
- **Unrecorded variants:** some early reverts and emulator option probes have no surviving
  candidate revision, individual benchmark, or match log in the sources above. If a result is
  recovered, add its conditions here rather than assigning it the outcome of a later, similar
  experiment.
