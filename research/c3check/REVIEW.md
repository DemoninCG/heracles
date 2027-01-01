# C3 arithmetic and archive review

**Verdict: keep word storage, widen intermediate calculations.** C3's final static scores stay below the mate range, including ZRT and all active correction terms, on the chosen network. A literal translation using signed 16-bit products or sums throughout would change play. A signed word covers −32,768…32,767. Widen operands **before** multiplying, adding or subtracting; a cast after overflow is too late. No completed C3 Mac binary was supplied for this review.

**31 December 2026 NZDT · Astra · [round table §39](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L1084-L1090), [§43](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L1184-L1203).** Review of the F3 winner called C3, distinct from the old `-DC3=3` build switch. No timing, assembly work, tuning, new games or reserved starts. One low-priority CPU worker. Do not change the played source or archives.

## Source identity and rule checks

[Pinned inputs](inputs.py) and [identity checks](identity.py) matched the three played sources and selected programs to F1–F3's recorded hashes, the current source to F4's hash `ae544d95ecc62a0f…`, and all 25 / 26 / 28 overrides to the corresponding C1 / C2 / C3 archive headers. The actual network copy beside `nnue_other.c` is byte-identical to the nomination. No F3 default changed among 73 parameters. At the time of review, current `engine.c` has gained `REPLY`, six group calibration parameters (identity defaults), and `qmc` (default off). Pin `build/engine-F3.c` to reproduce what was played.

* The [28 chosen settings](inputs.py) identify the expected player. The normal path uses a 1 MiB TT, an evaluation mask of 65,535 (256 KiB logical cache although the host reserves 512 KiB), two continuation histories, and pawn-structure history. Four-ply continuation is disabled by `slot4=0`; the four-ply **correction** is disabled by `wc4=0`. A write to that unused cell remains in the generic host code.
* [ZRT](../search37/build/engine-F3.c#L107-L116) is added on network misses. [Stand pat](../search37/build/engine-F3.c#L525-L544) uses `frc=1` on frontier cache hits and `qcorr=1` at the final evaluation, leaving material-only and predicted-beta returns alone. This differs from the earlier RC32 prototype.
* [Learning](../search37/build/engine-F3.c#L1000-L1008) uses `best − corrected` saved on entry. With `lfl=1`, fail-lows admit **all tactical winners**, including non-capturing promotions, subject to the existing bound and mate tests. The ledger's word “capture” is narrower than the code. The previous-move cell uses `last & 1023` when present. `transfer`, `hnd`, `cxl` and the post-F3 capture limit are off.
* The [active margins](../search37/build/engine-F3.c#L899-L927) include `rfpc=10`; copying 3.6's linear RFP table with new constants alone would change the search. `lmpn=1` adds one to the non-improving quiet limits. The [move budget](../search37/build/engine-F3.c#L478-L482) is tested every 64 counts. Search plus Q at a non-check horizon is two entries.

## Scope fixed before replay

1. Pin the archived F3 source, C3 settings and network, ZRT-14 and corresponding lane file. Compare settings to the match headers and named rules. Check the archive version against current source with `REPLY` disabled.
2. Derive integer bounds for legal material and active paths, distinguish storage from intermediates and deliberate modulo operations. Verify the existing schedule without generating one. Include ZRT and correction **together** with the network bounds. Recheck the last-round network separately if selected.
3. Recount C1, C2, C3, L36, S1 and S2. Verify opening IDs, families, paired colors, outcomes, caps and available work totals. Replay recorded move lists where present. Separate missing evidence from failures.
4. Rebuild the host player privately with assertions and wide observers. Check archived decisions and actual word excursions on a fixed sample (the first four C3 pairs, first eight C3 turns in both colors). Use targeted boundary tests too. Any narrowed value changing a score or a decision is a port blocker until handled explicitly. A host replay is not a Mac certification.

## Initial arithmetic

`engine-F3.c` SHA-256 `f35d1eed0d9c7519f441de5345d137bbd814e11038482b4385b4301c4cc7a70e`, `X2_WISE_P17_G2` `ae08456fe976a8ac…`, ZRT `dab4cad97b8f89ae…`. The [correction](../search37/build/engine-F3.c#L254-L280) uses weights 13, 11, 13, 13, 11 and 8. The largest magnitude before scaling is 69 × 1,024 = 70,656. The gain product reaches 20,348,928. With C division then signed shift the score adjustment is −311…+310. In contrast the [ordinary quiet score](../search37/build/engine-F3.c#L425-L459) uses four bounded terms and divisor six. Its numerator fits a signed word (±32,000), but the history term in the reduction multiplies by nine before shifting.

## Score bound

The first deliberately loose check, adding the three separate extrema, failed at **28,256 + 320 + 310 = 28,886** in the last head, 14 cp into the mate region. That bound combined incompatible positions. In [ZRT-14](../bigdata/zrt_eval_v2.h#L20-L82) all positive terms require a threatened enemy knight, bishop, rook or queen. Such a victim costs the opposing side at least 338 cp in [material](../../heracles/engine/tune.h#L24-L29). For a negative contribution exchange sides. Therefore the maximum of `material + ZRT` in either direction is no larger than the maximum one-sided material: ZRT is clamped at 320. In head 7 the independent positive NNUE sum is at most 272,150; `floor(272150/16) + 11247 + 310 = 28566`. Head 0 has no ZRT. [Check](ranges.py) takes the tighter of this bound and the per-material network bound plus the independent ZRT allowance in each direction. Always retain the host's mate guard and clamp.

The [last-round calibration check](calibration.py) considers the different formula in `engine.c` with gains 240, 248, 256, 264 and 272, offsets up to 6, after the neural readout has already been shifted to cp. Changing weight tables or rounding inside each lane is not equivalent in general. For example, two contributions of 8 and 8 give 1 cp after shifting, then `trunc(240/256) = 0`; separately rounding scaled contributions to nearest gives 8 and 8 and hence 1 cp. Test the actual post-readout operation. Scaling must precede ZRT and caching. All conclusions are conditional on the pinned network and phase map.

### Bounds for the original phase map and `X2_WISE_P17_G2`

Each column below includes material, ZRT and the full correction interval **before** the final clamp. These are conservative envelopes over legal piece inventories, not observed maxima. C3 uses the ordinary per-lane proof above. For calibration, the second proof bounds each signed lookup `f` by a line `D f(clamp(x)) ≤ a x + c`, `D=256`, `a≥0`. It checks all 128 indices and the lowest possible activation. Summing first over lanes permits bounding each piece by its best distinct squares in each view. The two sides share one legal material inventory per color and the total phase restriction. The extreme buckets also use explicit pawn-ending king placements and a separate per-material bound above a 9,050 cp imbalance. Taking the tighter of independently valid bounds is safe. No fitted examples enter either proof.

| Head | Total phase | C3 bound | Half step (248–264, ±3) | F4 extremes (240–272, ±6) |
|---|---|---:|---:|---:|
| 0 | 0 | −27,809…24,220 | −21,761…24,994 | −22,437…25,768 |
| 1 | 1–3 | −11,699…12,107 | −11,487…11,980 | −11,765…12,273 |
| 2 | 4–6 | −11,838…14,426 | −11,851…14,468 | −12,113…14,810 |
| 3 | 7–9 | −12,179…14,416 | −12,096…14,329 | −12,366…14,643 |
| 4 | 10–12 | −14,289…17,640 | −14,395…17,768 | −14,687…18,165 |
| 5 | 13–15 | −15,270…19,896 | −15,387…20,161 | −15,688…20,606 |
| 6 | 16–19 | −19,839…18,923 | −19,379…18,992 | −19,770…19,370 |
| 7 | 20–88 | −23,465…28,566 | −21,963…27,729 | −22,338…28,215 |

The second proof also gives ≤27,242 in magnitude at the C3 settings. The different methods explain why some wider parameter ranges have tighter printed bounds. For a fixed position the residual scaling is monotone in gain (direction depends on its sign); checking the endpoints covers intermediate gains. Only the pinned network's current phase map is covered. A changed head assignment, activation function, correction weight or output scale outside these intervals needs fresh bounds.

### Last-round export checks

**16:49 NZDT.** Both additional exports present at review passed `ranges.py`, `loader.py` and `calibration.py` with the current 25-entry phase map. These are candidate files, not a prediction of which model will be selected. Values are conservative magnitudes including ZRT and all C3 corrections.

| Export | Data / lanes SHA-256 prefixes | Mac activation limits | Largest positive LUT entry | C3 | Half step | Full F4 |
|---|---|---:|---:|---:|---:|---:|
| `X2_WISE_P17_G2` | `ae08456fe976a8ac` / `8d411c5f5ebd5cb1` | −32,101…32,720 | 32,737 | 27,242 | 27,729 | 28,215 |
| `X3_T80_MSE_560M` | `9d95c975995206a0` / `981c2844354111ee` | −32,605…32,616 | 32,750 | 26,640 | 27,108 | 27,575 |
| `X3_T80_P17_560M` | `8616404e5973ce50` / `2a0735f5e390beae` | −32,592…32,672 | 32,765 | 26,580 | 27,046 | 27,511 |

**Do not apply calibration to individual word entries.** In P17_G2 bucket 7, concatenated lane 205, q=127, multiplying 32,737 by 264 then dividing by 256 gives 33,760. Both X3 examples peak in bucket 0, lane 203, q=127; that operation gives 33,773 and 33,788. The second X3 peak leaves just **two** positive word units. This would overflow even at a positive half step. These are actual lookup entries; the example does not require finding a legal board reaching that particular index. Preserve the [host's post-sum, post-shift computation](../search37/engine.c#L112-L124) and its raw cache semantics.

### Neural path

* [Mac schedule](../../heracles/mac/nnue_lanes.py#L312-L383), SHA-256 prefix `8d411c5f5ebd5cb1`: all 112 shifted activation lanes fit, −32,101…32,720, before the possible one-unit low-half borrow. The two word subtotal segments stay within [−31,870,32,104] and [−32,533,30,856]. Host activations at scale four: −29,164…25,968. Keep the exact model/schedule pairing and folds. Packed-lane arithmetic uses the defined bit layout; a word index doubled before an unsigned saturation test need not be a signed score.
* [Curve construction](../../heracles/engine/nnue.c#L225-L230) requires 32-bit products and a 32-bit sum. The numerator lies in −514,832,219…536,362,624; rounded LUT entries in −31,423…32,737. [Independent loader recurrence](loader.py) reproduced all **229,376** outputs, including omitted zeroes. Absolute peaks for D0, D1, D2 through the final increment were 1,088,258,048, 17,322,136, 198,128. The [loader's rounding expression](../../heracles/mac/nnue_load.inc#L153-L168) ran from −2,059,296,109 to 2,145,483,264 on this model. Retain its deliberate modulo semantics.
* The overall two-view sum including bias needs a long (independent extrema −427,922…513,693). Shift by four **before** adding signed material. The new gain product alone may need up to `32105 × 272 = 8,732,560`. Preserve the original truncating `/256` on this signed product.
* Material is at most 11,247 cp per side, including promotions, and total phase ≤88 fits the signed byte. Clamp to 24 for the bucket lookup. ZRT's accumulator has a conservative magnitude bound of 4,945: per sign at most 15 pawn targets and 10 knights × 8 edges, using per-head weight maxima. Its indices `s+offset` range −33…152: compute in a signed type. The existing board has physical padding, but indexing outside the `sq[128]` subarray is not portable ISO C. Use a view spanning the whole padded object or explicit offboard handling in a portable port.
* [Exact endings](../search37/build/eval_masked.inc#L80-L192) bypass the network/ZRT path. KPK is at most 500 cp; even 15 non-kings valued at 950 plus 260 in corner/distance bonuses is safely below the threshold. Do not add ZRT again to a cached `static_score`. The cache stores the raw score including ZRT, **excluding** dynamic correction.

## Port checklist

The played [source](../search37/build/engine-F3.c) uses ordinary host `int` arithmetic for the following expressions. `Score` is explicitly signed 16-bit, moves and compact keys are unsigned, and the engine already uses longs in several of these paths. These are requirements on an eventual port, not a request to rewrite 3.6.

| Source in `engine-F3.c` | Exact range or conservative magnitude | Width and rule |
|---|---|---|
| [Correction](../search37/build/engine-F3.c#L254-L281) | individual terms ≤13,312; combined non-pawn term ≤26,624; full sum ±70,656; gain product ±20,348,928; quotient ±79,488 | Signed long through the final arithmetic shift, then word. `cv × 288 / 256` truncates toward zero **before** `>>8`. Fusing to `>>16` differs on 241 of 141,313 integer numerators; e.g. `cv=−228` gives −1 vs −2. Six cells at +500 give +151, or −137 if the sum wraps. |
| [Learning](../search37/build/engine-F3.c#L283-L319) | `best − corrected` ≤57,742 in magnitude; `×(depth+1)×11` ≤120,045,618; truncating `/64`, then clamp ±296 | Long difference and product. Even `296 × (150,186,140)` gives (44,400,55,056,41,440). After `/128`: (346,430,323). Decay product ≤440,320, or 28,180,480 in a 64× representation. |
| [History](../search37/build/engine-F3.c#L323-L395) | `35d²` first exceeds 32,767 at d=31, capped at 1,459 from d=7. Malus 2,188, continuation malus 3,829. Decay product ≤30,632,000. | Long before capping and for gravity products. A precomputed depth table with a saturated last row is safe. The 8× factor fits at 30,632; its product needs a long. Preserve signed floor in decay. Age product ≤24,000. |
| [Ordering](../search37/build/engine-F3.c#L411-L474) | Four terms at ±8,000 give ±32,000. The pawn term times four is also within ±32,000. Divisor `6 − 1 + 1 = 6`. | Word sum and signed truncating divide give −5,333…5,333. Seventh-rank priority 10,000; even tactical promotion evasions ≤18,802; hash overrides ±30,000. |
| [Reductions](../search37/build/engine-F3.c#L642-L695) | log product ≤1,125,721; `/709` ≤1,587. Blended `hist × 9` ≤47,997, and raw preferred quiet history can give 72,000. | Both products long. Arithmetic `>>14`, including negative nonmultiples. The release's table builder already multiplies in 32 bits and the [assembly reduction](../../heracles/mac/core68k.S#L3273-L3282) takes a signed product's high word. |
| [Pruning](../search37/build/engine-F3.c#L899-L939) | Reverse-futility margins at depths 1–6: 87,164,231,288,335,372; improving subtracts 59. At d=188 the quadratic term would be 175,780. | Long if computed before the depth test, or guard `d≤6` first. The child futility margin is still **linear**. Null gap can exceed a signed word; widen **both** subtraction and `×6` before `/1024` and cap 3. |
| [Windows](../search37/build/engine-F3.c#L848-L862), [Q](../search37/build/engine-F3.c#L525-L624) | Endpoints fit; `beta−alpha` can be 60,000. Delta estimate ≤28,871+1,020+220=30,111. Material padding ≤782, Q padding 600. | Long for arbitrary differences. Do not infer a zero window from a signed wrapped difference. See the explicit narrowing fixture below. |

Root iteration ≤63, plus a possible root check extension, plus at most two net plies per descent through ply 62 gives the loose depth bound 188. Same-ply exclusion reduces depth. A signed byte cannot be justified by this bound alone: preserve the [TT depth clamp](../../heracles/engine/tt.c#L177-L182) to 127. Mate normalization adds at most 63 to a bounded score; maintain [strict mate tests](../../heracles/engine/tt.h#L41-L52). Do not feed the −31,000 / 32,767 missing-value sentinels to arithmetic. SEE uses nonpositive thresholds down to −348, values at most 20,000 and promotion gain at most 850; its positive recurrence never increases above the largest attacker.

Use unsigned long operations for Zobrist products/folding, byte offsets and work counters. A continuation index fits 15 bits but twice it reaches 65,534 bytes. The pawn-history bank has 65,536 words. Counts of 65,536 and 163,840 do not fit even an unsigned word. Intentional modulo hashing, packed move flags, score signs and table index arithmetic are different quantities.

### Reproduced Q narrowing

`r1bqkbnr/pppppppp/8/8/1n6/K7/8/8 w kq - 0 40` is valid and White is not in check. Injecting `[28870,28871]` at Q gives a lazy stand of −4,151. The [explicit cast](../search37/build/engine-F3.c#L606) turns `28870 − (−4151) − 220 = 32,801` into **−32,735**. `minimum_victim` switches from king to pawn, generating one capture (`a3b4`) instead of none. The subsequent delta check rejects it; the recorded Q result remains −4,151. This is a constructed window, not a claim that this path occurred in the matches. The [Mac generator](../../heracles/mac/core68k.S#L5060-L5081) documents that wrap and [WORTH](../../heracles/mac/core68k.S#L193-L210) compares the unshifted need as unsigned. For parity preserve that behavior explicitly, or prove that changing the candidate list cannot change search, including ordering and any new limit on Q captures.

## Measured excursions

**15:33 NZDT.** [Probe](probe.py) and [counters](observe.h). The played binary `20e2b446b7c4426f…` matched all **64 archived C3 moves**. The instrumented F3 rebuild with `CHECK_KEYS` and a second build from the current F4 source `ae544d95ecc62a0f…` at C3 settings each matched that binary on **all five fields**: move, score, completed depth, counts and network misses. Total 4,194,304 counts and 1,875,040 misses. The archives themselves contain moves and aggregate work, not per-turn five-field replies. Input: `dev2` 4096–4099, both colors, first eight C3 turns per game, new state per game, same within-game move prefixes. Sample digest `3c46aea53db57a4d…`. The test window above ran separately.

| Observed expression | Minimum…maximum | Outside signed 16 bits / observations |
|---|---:|---:|
| Weighted correction numerator | −62,819…61,209 | 1,298 / 2,750,980 |
| Numerator × gain | −18,091,872…17,628,192 | 2,556,396 / 2,750,980 |
| After `/256`, before `>>8` | −70,671…68,860 | 2,148 / 2,750,980 |
| Final correction | −277…268 | 0 / 2,750,980 |
| Error × (depth + 1) × 11 | −46,860…86,768 | 108 / 131,856 |
| Bonus × 150 / × 186 / × 140, before division | peaks 44,400 / 55,056 / 41,440 | 561 / 704 / 520 of 131,856 writers respectively |
| Correction decay product | −432,580…440,320 | 5,315 / 897,453 |
| History decay product | −29,693,895…30,632,000 | 1,258,236 / 1,563,726 |
| Ordinary quiet numerator | −25,986…32,000 | 0 / 11,024,736 |
| LMR log product | 78,961…650,988 | 1,591,317 / 1,591,317 |
| LMR history × 9 | −52,209…72,000 | 5,513 / 1,591,317 |
| Null gap × 6 | 204…174,984 | 54 / 160,032 |
| Window width | 1…60,000 | 602 / 2,739,819 |
| Q generator need after subtracting delta | −220…2,275 | 0 / 736,610 |
| Corrected static, before clamp | −2,502…2,571 | 0 / 2,750,980 |
| Main TT normalized score | −28,998…28,999 | 0 / 769,995 |

The first observed numerator outside the range was −34,162. Narrowing only that sum to +31,374 would give **+137 instead of −151 cp**. The first overflowing reduction product, +42,525, would change `>>14` from +2 to −2. The 55,056 non-pawn scaling product would give −81 rather than +430. These are counterfactuals at actual call sites. The host kept the correct values. A phase of 26 also occurred, so the phase clamp really is necessary. The explicit Q cast did not wrap in this sample.

## Independent archive checks

[Recount](recount.py) uses the named development slices only. All counts below come from completed archives. The scripts do not use the original runners' score summaries.

### Self-play

All 14,336 games and 1,767,489 plies replayed legally. Opening IDs, color reversals, family IDs, final outcomes including draw claims and the six 400-ply caps agreed. The aggregate turn counts matched the moves, and recorded aggregate depth and work were within their limits. Each pair contributes equally; the original cluster-robust normal interval was reproduced before conversion to Elo.

| Archive | Pairs / families | W / D / L | Plies | Counts per side (aggregated) | Elo [95%] |
|---|---:|---:|---:|---:|---:|
| C1 vs RC32+E | 2,048 / 1,832 | 1,244 / 1,771 / 1,081 | 501,047 | 15,313,457,414 / 15,276,557,977 | +13.83 [6.62,21.06] |
| C2 vs C1 | 2,048 / 1,835 | 1,432 / 1,473 / 1,191 | 504,580 | 15,344,745,685 / 15,388,821,588 | +20.47 [12.69,28.26] |
| C3 vs C2 | 2,048 / 1,829 | 1,309 / 1,778 / 1,009 | 496,127 | 15,163,729,089 / 15,142,733,734 | +25.49 [18.21,32.80] |
| L36: C2 vs 3.6 | 1,024 / 968 | 880 / 776 / 392 | 265,735 | 20,110,758,658 / 20,089,891,336 | +84.41 [73.60,95.38] |

The first three used 65,536 counts per search and L36 used 163,840, with early finishes allowed. The 131,830,695,481 counts above are sums of reported work. Individual search budgets cannot be reconstructed from pair aggregates. The archive replay checked legal moves and each final position's result; it did not independently rerun every search or check for an earlier optional draw claim. Recount JSON SHA-256 `f75b354492b18d8bc456cced1e0d0323275c4579cdcaff255b09da48e306762f`.

### External opponents

S1 contains 2,048 pairs (499 opening families, 511,268 plies); S2 contains 3,072 pairs (491 families, 765,482 plies). Each player met each opponent on the same 512 openings in both colors. Checked the design, full Cartesian coverage, family IDs, ply counts, termination labels, legal score categories, checkmate parity and draw scores. Each cell is wins/draws/losses from Heracles' perspective.

| Archive / player | Ethereal 12.00, depth 12 | Stockfish 19, 3,600 nodes |
|---|---:|---:|
| S1 3.6 | 447/283/294 | 244/366/414 |
| S1 C2 | 516/312/196 | 317/357/350 |
| S2 3.6 | 401/335/288 | 243/378/403 |
| S2 C2 | 547/273/204 | 307/358/359 |
| S2 C3 | 590/284/150 | 311/375/338 |

Equal opponent weighting, 10,000 paired family resamples, seed 1: S1 C2 over 3.6 +53.52 [36.56,70.15]; S2 C3 over C2 +23.55 [7.00,40.15], and C3 over 3.6 +83.36 [67.63,99.40]. Pooling S1 and S2 within opponent gives C2 over 3.6 +71.29 and +42.05, mean +56.67. These agree with the ledger. [S1 and S2 store only outcomes and lengths](../search37/foreign.py#L158-L166); they cannot establish move legality, per-turn work or which executable actually ran. Their design records and source mappings are consistent with the report.

## Reproduction

Run from the repository root with Python, NumPy, python-chess, and GCC on this host. The runner verifies its input hashes, uses the played C source and writes private outputs under `research/c3check/build/`. The checks are also usable one at a time.

```powershell
python -B research/c3check/identity.py
python -B research/limit.py 1 research/c3check/ranges.py --then research/c3check/loader.py --then research/c3check/calibration.py
python -B research/limit.py 1 research/c3check/probe.py --then research/c3check/recount.py
```

For a replacement with **the same architecture and phase map**, pass `--model path/to/NAME.nnue_data_v33.h` to each of `ranges.py`, `loader.py`, `calibration.py`. The corresponding `NAME.nnue_lanes.h` must already exist. A failed upper bound means that the proof did not clear that candidate. It is not itself a reachable overflow. A new phase map requires changing the material constraints first.

The long archive job and the first arithmetic checks used Windows job slots 1 and 0, which share CPU mask `0x4`. Foreground follow-up checks used the same affinity and below-normal priority under concurrent load. No frame, speed or clock comparisons. The first private observer build lacked standard integer and I/O includes; these were added to the observer only.
