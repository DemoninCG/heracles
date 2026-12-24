# Heracles 3.6 on Carlini’s Pentium Pro: effective search speed and historical checks

## What are the two machines and what is held constant?

### Takeaway

For a carefully optimized native, single-threaded port with the same search, evaluation and table sizes, I would model **160× the Mac’s throughput (7.32 doublings)**, use **110–220× (6.78–7.78)** as the main range and test **80–300× (6.32–8.23)** for sensitivity. These are engineering estimates from linked chess measurements, with the largest uncertainty at the transition from the 68000 to early x86.

### Cited Findings

- Carlini reports a **200 MHz Intel Pentium Pro, Intel VS440FX motherboard, 64 MB of SIMM RAM at 66 MHz**, with a custom boot environment running 32-bit protected-mode code. His Stockfish port runs on one core without SIMD or 64-bit integer registers. The processor debuted in November 1995; 1996 is the hardware era of the experiment. [Carlini, “Technical details: Hardware & OS” and “Porting Stockfish 17”](https://nicholas.carlini.com/writing/2026/algorithmic-improvements-chess.html).
- The target Macintosh Plus has a **7.8336 MHz MC68000, 4 MB RAM**. The 68000 supports 32-bit operands but has a **16-bit external data bus**. Video and the CPU alternate RAM access during active display; the hardware reference gives about 6 MHz average RAM access, which is a bus figure. [Motorola manual, §1](https://www.nxp.com/docs/en/reference-manual/MC68000UM.pdf); [Mac Plus hardware reference, “Overview” and RAM section](https://linux-mac68k.sourceforge.net/devel/plushw.php); [local README.md:20–25, 39, 63](../../README.md#L20).
- Intel describes out-of-order, speculative execution with register renaming, retirement of up to **three micro-ops/cycle**, separate **8 KiB instruction and 8 KiB data L1**, unified full-speed in-package L2 and a separate 64-bit system bus. **256 and 512 KiB** L2 variants existed at 200 MHz. Contemporary testing warns of disappointing 16-bit performance. [Bhandarkar & Ding, Intel, pp. 1–3](https://users.ece.utexas.edu/~ljohn/teaching/382m-15/reading/bhandarkar.pdf); [Slater, *Microprocessor Report*, Nov 1995, especially Table 1](https://www.cecs.uci.edu/~papers/mpr/MPR/ARTICLES/091501.pdf).
- The local 3.6 **candidate** `749effc` (version string still 3.5 in the plan) does **890.17 Heracles counts/s** on the Mac suite. Its 40 moves/2 hours match uses clock scale 0.95 and no book, pondering or tablebases. The project uses 123,728 cycles/tick and converts at 60 ticks/s. [Final plan:5–7](../../heracles/review/measurement/v35/speed/final33/plan.md#L5); [match33.py:6](../../heracles/review/measurement/v35/speed/final33/match33.py#L6); [lab.py:28,136,167](../../heracles/review/measurement/v35/speed/lab.py#L28). The 68000 search-core assembly step was itself **1.475×** on the optimization path; the network, capture generators and start-up step was **1.119×**. [Speed README:7–25,37,83–91](../../heracles/review/measurement/v35/speed/README.md#L7).
- The candidate’s allocation list starts at **1 MiB search hash**, with smaller fallbacks; the evaluation cache alone is **512 KiB**. Search probes index a pair of entries by masked hash. [Candidate `mac/main_mac.c`:710–734](../../heracles/build/fast35/tuned/heracles/mac/main_mac.c#L710); [`engine/eval.c`:19–28](../../heracles/build/fast35/tuned/heracles/engine/eval.c#L19); [`engine/tt.c`:5–22,123–130](../../heracles/build/fast35/tuned/heracles/engine/tt.c#L123). These are local build-tree links at commit `749effc`; [speed README:133](../../heracles/review/measurement/v35/speed/README.md#L133) also reports 1 MiB for the earlier exact build.

### Inferences

- Clock alone gives `200/7.8336 = 25.53×`. The central estimate requires about 6.3× more useful work per nominal clock. Native 32-bit integer code, a fast instruction cache, concurrent execution and fast integer operations help. Branches, dependent table lookups, register pressure and a working set larger than L2 restrict the gain. The measured x86 ratios below **already include** architecture and memory effects. Adding separate factors for word size, clock, caches, assembly, SIMD or 16× the RAM would double count or change the question.
- The Mac suite implies `123728 × 60 / 890.17 ≈ 8,340` modeled 68000 cycles/count. The proposed range requires roughly **2,043–1,021 PPro cycles/count**, about **1,404** centrally. This is a falsifiable target for a native build. Preserve the hash sizes for a fixed-work comparison. A larger hash might improve search efficiency at long controls, but changes the search tree and cache behavior; give it no automatic bonus.

### Gaps

- No direct paired Heracles timing or fixed-node chess benchmark spanning these exact machines surfaced. Carlini does not identify the L2 variant in the article. His separate engine rewrites, tuning and compiler gains are not portable multipliers. The Mac suite is emulated; the 0.95 setting is calibrated against MAME, not a physical Heracles run.

## How do actual chess timings connect the machines?

### Takeaway

REBEL Decade 1.2 measures **70.70×** from a 386SX/16 to a PPro 200. Larry Kaufman’s period cross-architecture chess estimates give **114–154×** from the modeled Mac via that 386. Via a 486SX/25, Decade and REBEL 8 give **217–220×**. The disagreement between the two routes is informative.

### Cited Findings

- Kaufman’s “Chess Mips” (CM) unit uses an IBM AT 8 MHz as 1. He combined several C and translated assembly chess programs, explicitly distinguished compilers from assembly skill, proposed **MHz/6 for optimized 68000 assembly** and expected roughly 10–20% error. In “Chess Mips Revisited” he reports further tests including a portable Don Dailey/Kaufman C engine, **386SX/16 = 2.0 CM with one wait state or 2.7 with zero; cached 486/25 = 11.4 CM**. He retains the 68000 estimate for zero wait states and warns that personal computers can be slower. [*Computer Chess Reports Quarterly* 1(2), scan p. 8, “Chess Mips”](https://www.chesscomputeruk.com/Computer_Chess_Reports_Quarterly_1990q2.pdf#page=8), [local OCR:1747–1769,1791–1803](file:///home/corban/chessmaster/ocr/ccuk_scan/txt/Computer_Chess_Reports_Quarterly_1990q2.txt#L1747); [1(3), scan p. 6, “Chess Mips Revisited”](https://www.chesscomputeruk.com/Computer_Chess_Reports_Quarterly_1990q3.1.pdf#page=6), [local OCR:1272–1333](file:///home/corban/chessmaster/ocr/ccuk_scan/txt/Computer_Chess_Reports_Quarterly_1990q3.1.txt#L1272). The archive indexes both [here](https://www.chesscomputeruk.com/html/computer_chess_reports.html).
- REBEL’s own [benchmark, verified archive copy](https://web.archive.org/web/20260508130155/https://www.rebel.nl/benchold.htm) ([original](https://www.rebel.nl/benchold.htm)) requires BT06/BT16/BT20 from BT2630, **fixed ply 9, completion of the search, exact node totals**, and 4 MB hash for REBEL 8. Multiple submissions for a CPU were averaged. REBEL is described as optimized assembler by [the publisher](https://web.archive.org/web/20260508111558/https://www.rebel.nl/authors.htm). The following are the published times converted to seconds, summed separately within each engine:

| CPU | Decade 1.2: BT06, BT16, BT20 = total s | REBEL 8: BT06, BT16, BT20 = total s |
|---|---:|---:|
| 386SX/16 | 4,563 + 32,298 + 8,177 = 45,038 | — |
| 486SX/25 | 1,431 + 10,742 + 2,871 = 15,044 | 474 + 7,044 + 647 = 8,165 |
| 486DX/50 | 478 + 3,370 + 878 = 4,726 | 148 + 2,101 + 192 = 2,441 |
| 486DX2/66 | 455 + 3,218 + 855 = 4,528 | 142 + 2,023 + 188 = 2,353 |
| Pentium 90 | 189 + 1,351 + 370 = 1,910 | 62 + 906 + 82 = 1,050 |
| Pentium 200 | 90 + 650 + 170 = 910 | 28 + 414 + 38 = 480 |
| Pentium 200 MMX | 64 + 478 + 128 = 670 | 18 + 276 + 25 = 319 |
| Pentium Pro 200 | 62 + 458 + 117 = 637 | 19 + 296 + 26 = 341 |

- A second set of fixed-depth positions in [REBEL 10](https://web.archive.org/web/20260421005351/https://www.rebel.nl/bench.htm) gives `(80+311+487)/(25+114+186) = 2.70×` from P90 to PPro 200; [Decade and REBEL 8](https://web.archive.org/web/20260508130155/https://www.rebel.nl/benchold.htm) give **3.00× and 3.08×**. The “performance” column on REBEL 10’s page is a benchmark estimate, separate from game results.

### Inferences

- Use Kaufman’s 68000 divisor and the project’s clock scale once: `7.8336 × .95 / 6 = 1.2403 CM`. Without the .95 proxy, 1.3056 CM, so all multipliers below fall 5%. Treating the 6 MHz RAM access rate as the CPU frequency as well would charge contention twice.
- **386 route:** `45,038 / 637 = 70.703×` (6.14 doublings; individual positions 73.60, 70.52, 69.89×). Multiply by `2.0–2.7 / 1.2403` → **114–154×**. **486 route:** `15,044/637 = 23.62×` or `8,165/341 = 23.94×`; multiply by `11.4/1.2403` → **217–220×**. The latter assumes the benchmark’s SX/25 matches Kaufman’s cached 486/25. Decade measures only `45,038/15,044 = 2.99×` for 386→486 versus Kaufman’s `11.4/(2.7–2.0) = 4.22–5.70×`. This directly locates the uncertainty; the two routes share evidence. The log midpoint `√(114×220) ≈ 158` motivates **160×**. The wider stress range is judgmental, allowing for cache, code and workload differences beyond these estimates; neither range is a confidence interval.
- Same-clock PPro/Pentium gains are `910/637 = 1.43×` and `480/341 = 1.41×`. The PPro is within about 7% of the **MMX 200** on both engines, in opposite directions. That makes SSDF’s MMX a useful proxy for *these* tests. The node totals on [REBEL’s page](https://web.archive.org/web/20260508130155/https://www.rebel.nl/benchold.htm) imply 38.9k Decade nodes/s and 65.3k REBEL 8 nodes/s **on the very same PPro**. Dividing either by Heracles’ 890 would mix different work and accounting per node.
- At 890.17 Mac counts/s, **110–220×** implies **98k–196k Heracles counts/s**, centrally **142k**. At an average 180 s/move, roughly **17.6–35.3 million** counts instead of **160k**, before time management. For a different clock use `D = log₂(speed × seconds_PPro / seconds_Mac)`. Against the 180-second Mac baseline, 1, 10 and 30 s/move on PPro yield **−0.71 to +0.29**, **+2.61 to +3.61**, **+4.20 to +5.20** doublings. The 1-second central case is slightly *below* Mac tournament compute. No credit for pondering on either side. [Mac time control](../../heracles/review/measurement/v35/speed/final33/plan.md#L7); [Carlini’s fixed times and classical extrapolation](https://nicholas.carlini.com/writing/2026/algorithmic-improvements-chess.html).

### Gaps

- The REBEL samples are contributed timings from three positions dominated by BT16, without complete motherboard/cache or run-count records. Kaufman’s initial cross-ISA comparison is a judgment from chess workloads, with no raw matched 68000/386 listing. Neither measures Heracles’ sparse neural evaluation or deep-search cache behavior.

## How much strength gain is consistent with historical games and diminishing returns?

### Takeaway

Observed same-version SSDF differences support roughly **40–60 list points per doubling** for comparable PC hardware steps, with substantial scatter. For Heracles, a declining slope gives an illustrative **+250 to +370** on the project’s *conditional* external scale at the same 40/2 control. **+400 to +460** requires retaining almost the full local slope. These are scenario checks, not bounds on FIDE strength.

### Cited Findings

- The **2023-12-31 [SSDF long list](https://ssdf.bosjo.net/long.txt)** covers 164,540 games by 440 computers. [Rules](https://ssdf.bosjo.net/list.htm): 40/2 then 20/1, two PCs for PC matches. [Hardware](https://ssdf.bosjo.net/hardware.htm): P90 with 8–16 MB, P200 **MMX** with 32–64 MB. All rows below are from that one list. Cells give rating, published +/− margins and games against the pool; deltas are differences of those ratings.

| Program | Slower | Faster | Δ |
|---|---:|---:|---:|
| **68000/12 → 68030/36** | | | |
| Mephisto Portorose | 1952 +24/−23 (867) | 2145 +43/−38 (407) | +193 |
| Mephisto Lyon | 2008 ±20 (1,190) | 2156 +28/−27 (716) | +148 |
| Mephisto Vancouver | 2009 ±20 (1,159) | 2133 +36/−33 (471) | +124 |
| **486/50–66 → Pentium 90** | | | |
| Genius 3 | 2259 +24/−23 (910) | 2315 ±24 (845) | +56 |
| Genius 4 DOS | 2271 ±23 (900) | 2307 +23/−22 (944) | +36 |
| MChess Pro 4 | 2214 +24/−23 (846) | 2259 +29/−28 (578) | +45 |
| MChess Pro 5 | 2233 ±26 (691) | 2310 +26/−25 (769) | +77 |
| Hiarcs 3 | 2201 ±23 (865) | 2277 +30/−29 (545) | +76 |
| Rebel 6 | 2201 ±23 (887) | 2310 +31/−29 (540) | +109 |
| Rebel 7 | 2231 +24/−25 (777) | 2302 +25/−24 (819) | +71 |
| Fritz 3 | 2164 ±19 (1,246) | 2248 ±18 (1,478) | +84 |
| **Pentium 90 → Pentium 200 MMX** | | | |
| Rebel 8 | 2342 ±18 (1,435) | 2414 +21/−22 (1,011) | +72 |
| Rebel 9 | 2343 ±22 (970) | 2425 ±23 (920) | +82 |
| Hiarcs 6 | 2339 ±18 (1,437) | 2424 ±24 (829) | +85 |
| Genius 5 DOS | 2336 ±17 (1,558) | 2397 ±20 (1,197) | +61 |
| MChess Pro 6 | 2317 +16/−17 (1,726) | 2412 ±24 (831) | +95 |

- Kaufman reported **64** points/doubling from a newer *Ply* study, versus **75** earlier; he chose **60.2** allowing for engine-vs-engine exaggeration. [CCR 1992–93, scan p. 7](https://www.chesscomputeruk.com/Computer_Chess_Reports_1992-93.pdf#page=7); [OCR:1838–1849](file:///home/corban/chessmaster/ocr/ccuk_scan/txt/Computer_Chess_Reports_1992-93.txt#L1838). His later P90 adjustment was **+65** over a 486DX/50 or DX2/66. [CCR 5(2), p. 39](https://www.chesscomputeruk.com/Computer_Chess_Reports_Vol5_No2_-pgs_37-72-.pdf#page=3); [OCR:305–334,354–361](file:///home/corban/chessmaster/ocr/ccuk_scan/txt/Computer_Chess_Reports_Vol5_No2_-pgs_37-72-.txt#L305). These are historical judgments, overlapping the Swedish data.
- [Kai Laskos, Houdini 3 fixed-node self-play, 2013](https://talkchess.com/viewtopic.php?t=48733): from **128k→256k→512k→1,024k→2,048k→4,096k** nodes/move, the gains were **136, 134, 115, 93, 79** self-play Elo, respectively; about 2,000 games per step for the first three and 1,000 each for the last two. [Stockfish 8, single-core doubling tests](https://chess.ultimaiq.net/scalability.htm) report **127, 117, 111, 83, 80, 63, 44, 42** for successive time doublings, 200 games/step, with hash increasing between tests. [Heinz, *New Self-Play Results in Computer Chess*, 2001](https://doi.org/10.1007/3-540-45579-5_18) reports 24,000 Fritz 6 games and a decline from **169 to 84 Elo per added iteration** at depths 6 and 12, respectively. Iterations need not cost one doubling.
- Local predecessor X01 factorial: **+98.1 ±3.2** and **+70.6 ±2.9** per √2 more counts around 16,384 and 98,304, respectively, or about **196 and 141 self-play Elo/doubling**. [F1 plan:26–28,44–45](../../heracles/review/measurement/method/F1/plan.md#L26); [results:47–57,83–91](../../heracles/review/measurement/method/README.md#L47). The project has used **κ = 2.37** for a provisional conversion from self-play differences. [Speed README:43,59,65](../../heracles/review/measurement/v35/speed/README.md#L43).

### Inferences

- Best intersection of game and speed data: [SSDF Rebel 8](https://ssdf.bosjo.net/long.txt) **+72**, [its own matching P90→MMX benchmark](https://web.archive.org/web/20260508130155/https://www.rebel.nl/benchold.htm) **1,050/319 = 3.29×** → `72/log₂(3.29) = 41.9` points/doubling. The five-program mean is **+79**. On 486→P90, **+69.25** mean, **+73.5** median over eight pairs, with REBEL proxy speed **2.24–2.47×**, gives roughly **53–59** points/doubling using the mean. The [Kaufman 68000→68030 estimates](https://www.chesscomputeruk.com/Computer_Chess_Reports_Quarterly_1990q3.1.pdf#page=6) give `11.3/2 = 5.65×`, or 2.50 doublings for the first three pairs, implying about **77, 59 and 50** points/doubling. Ports, RAM, books and opponent mix can differ; the SSDF rows are not controlled speed trials.
- **Sensitivity calculation**, so the writer can substitute a different κ or slope: local per-doubling slope retention `(70.6/98.1)^(1/log₂6) = .881`; Houdini endpoint retention `(79/136)^(1/4) = .873`. Try **r=.88** for continued decay, **.95** as a deliberately milder case, **1** as the flat case. Treat 141 as the local derivative at 98,304. With `b=log₂(890.17×180/98304)=0.705`, `D=log₂(speed)`, integrate `141 × r^(b+x) / κ` for `0 ≤ x ≤ D`: gain `= (141/κ) r^b (1−r^D)/(−ln r)`; at `r=1` use `141D/κ`. With κ=2.37:

| Assumed speed | r=.88 | r=.95 | Flat |
|---|---:|---:|---:|
| 110× | +247 | +329 | +403 |
| 160× | +259 | +350 | +436 |
| 220× | +268 | +368 | +463 |

- In the main speed interval, a constant **41.9** from REBEL 8 would give **+284–326 SSDF points**; Kaufman’s `200 log₁₀(speed)` gives **+408–468**. Use these as alternative checks. Applying κ again to SSDF, or adding historical gains to the self-play projection, would count the same effect twice.

### Gaps

- No external list validates the conversion of X01 self-play to human Elo over seven doublings. The measured Heracles slope covers only an early interval; the first modeled Mac point is already above it. Decline, κ, training for the deeper regime, and differences in engine node definitions matter more here than resolving 150× versus 180×. A native timing plus a higher-budget matched Heracles ladder would be the decisive tests.
