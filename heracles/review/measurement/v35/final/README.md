# Heracles 3.5 · H112 Tempo + SPSA + RAM Portfolio + P20–P22

*Moved on 2026-12-25: the release files named below as `heracles/build/v35/final/` are now in `heracles/releases/3.5/` (the PGN compressed).*

[Engine manifest](evidence/engine.json) · [match identities](evidence/pins.json) ·
[build script](../mac_build/build_v35.py) · [verification record](../mac_build/v35_d37r4_p22.json)

**The decided engine is `v35_d37r4_p22`.** The Mac banner and UCI name read
**Heracles 3.5**. The tournament image is
`heracles/build/v35/final/Heracles-3.5.dsk`; `uci` in the same directory is its
Linux reference, and `probe` is its host 1.0 MiB TT replay oracle.

Also in `heracles/build/v35/final/`:

* `Heracles-3.5.dc42` wraps the exact tested 819,200-byte disk for Apple Disk
  Copy 4.2 (819,284 bytes, data checksum `0xD00D0FF8`).
* `Heracles-3.5-source.tar.gz` contains the standalone `engine/` and `mac/`
  sources (42 files). Unpacking and compiling it reproduced the exact Linux UCI
  SHA-256 (`d1272802...`) and passed all 11 host perfts (`16,675,186` nodes).
* `Heracles-3.5-vs-3.3.pgn` contains all 2,400 games. Reading it back with
  `python-chess` reproduced all 2,400 games and all 333,720 moves in the
  [turn log](evidence/clock.jsonl.gz).

## 3.5 vs released 3.3

[Result](evidence/clock.json) · [complete turn log](evidence/clock.jsonl.gz) ·
[C replay](evidence/stops.json) · [independent audit and PGN export](audit35.py)

**Heracles 3.5 scored 72.04% against released 3.3, gaining +164.4 self-play Elo
(paired 95% interval: +153.0 to +176.2).** Testing directly against the 3.3
anchor avoids chaining uncertainty across versions for future external FIDE
calibration. Against [locked Heracles 3.4](../../v34/final/README.md#34-vs-released-33)
(+94.8 [+84.1, +105.7] vs 3.3 on the same cyclic 40/2 rules), this corresponds
to an indirect gain of **+69.6 ± 15.9 self-play Elo** ([+53.8, +85.5]) while
searching **+14.00% faster live** on the 7.8336 MHz 68000 (509.8 vs 447.2
counts/s). As with 3.4, the [external rating for 3.3](../../method/v33/README.md)
comes from games against other opponents; this self-play match does not by
itself establish an external FIDE rating for 3.5.

| 3.5 playing | Wins | Draws | Losses | Points | Score |
|:--|--:|--:|--:|--:|--:|
| White | 716 | 379 | 105 | 905½ / 1,200 | 75.46% |
| Black | 603 | 441 | 156 | 823½ / 1,200 | 68.62% |
| **Both** | **1,319** | **820** | **261** | **1,729 / 2,400** | **72.04%** |

3.5 won **801** opening pairs, tied **310**, and lost **89** (a 9.0:1 pair
win-to-loss ratio). It scored 0, ½, 1, 1½, and 2 points in
**16 / 73 / 310 / 439 / 362** pairs respectively. The 95% score interval was
**70.69–73.39%** using the sample standard deviation of the 1,200 pair means
(z = 32.02). The two-sided paired sign-flip test gives **p = 1.806 × 10⁻¹⁴⁹**.

All 1,580 decisive games ended in checkmate. The draws were 609 threefold
repetitions, 104 fifty-move claims, 96 for insufficient material, 6 stalemates,
and 5 at the 400-ply cap. Scoring every capped game as a loss for 3.5 gives
**+163.5 [+152.0, +175.4]**; as a win, **+165.3 [+153.8, +177.2]**.

### Clock and replay

| Measured in the games | 3.5 | 3.3 | 3.4 (reference match) |
|:--|--:|--:|--:|
| Turns | 167,113 | 166,607 | 173,968 |
| Charged time (60 Hz ticks) | 1,832,415,692 | 1,848,563,062 | 1,890,701,635 |
| Search counts | 15,568,880,614 | 17,387,268,957 | 14,091,106,049 |
| Counts/s (60 Hz) | **509.8** | 564.3 | 447.2 |
| Mean completed depth | 12.18 | 14.02 | 12.35 |
| Hard search stops | 19,270 | 19,663 | 13,977 |

3.5 used **99.13% of 3.3's time** and searched only **10.46% fewer counts**
(halving 3.4's 21.94% count deficit). Neither player flagged or made an illegal
move. The clock audit reconstructed every balance, move, and result. Both host
C probes replayed all **333,720 submissions** (`167,113` for 3.5, `166,607` for
3.3) at their recorded stops and matched the Mac move, score, completed depth,
and count every time.

### Match design and block consistency

The [match runner](match35.py) fixed the engine choice, [disk and probe hashes](evidence/pins.json),
and 1,200 untouched `Mac-later` opening starts before play. Both guests booted
afresh for every game under `Max Plus --core jit --clock-scale 0.95` with
thermal guard (`power-saver`, peak 76.4 °C across 3h 24m). Play started at move
nine with eight free moves counting toward the first 40-move / 2-hour period;
no book, pondering, tablebases, count limit, or score adjudication.

| Opening block (`8moves_v3`) | Pairs | Score | Elo (95% CI) | Penta `[0, ½, 1, 1½, 2]` | Node ratio |
|:--|--:|--:|--:|:--|--:|
| `[29368, 29600)` | 232 | 71.66% | +161.1 [+135.3, +188.8] | `[5, 12, 60, 87, 68]` | 0.896 |
| `[30624, 31000)` | 376 | 71.21% | +157.3 [+137.0, +178.7] | `[7, 22, 102, 135, 110]` | 0.894 |
| `[32624, 33000)` | 376 | 72.54% | +168.7 [+148.7, +189.9] | `[3, 23, 97, 138, 115]` | 0.897 |
| `[34484, 34700)` | 216 | 73.03% | +173.1 [+146.2, +202.0] | `[1, 16, 51, 79, 69]` | 0.895 |
| **Combined** | **1,200** | **72.04%** | **+164.4 [+153.0, +176.2]** | **`[16, 73, 310, 439, 362]`** | **0.895** |

Every opening occurs once among all 34,700 public FENs under the exclusion key
and has zero overlap with prior 3.4/W2/W3 matches, P1 fit positions, or
fixed-work timing suites.

## What is frozen in Heracles 3.5

Built on top of the locked 3.4 `H112` (BIG20 seed 2, QA128/K90T8) foundation
and GPT-6.3 Astra's Round Table superoptimization lane:

1. **Astra's `W112_s2-loop` (`P20 + P21`) + `P22` flags** (`+12.206%` fixed-work
   throughput over 3.4 before 3.5's RAM portfolio, plus `+0.295%` from `P22`
   GCC/Retro68 codegen flags, bit-exact).
2. **§11 Tempo Bias Calibration (`NNUE_B1[0..7]`):** Fixed phase-uniform
   side-to-move bias adjustment (`T = +12 cp` folded directly into `NNUE_B1` at
   export). **+46.42 [+27.11, +66.01] Elo** at 98k over locked 3.4 at **0
   cycles, 0 RAM, and 0 disk bytes**.
3. **§16 Group A + Group B SPSA Search Retuning for H112:** Two 60-iteration
   SPSA groups trained on top of §11 `t12` (`groupA`: RFP/razoring/NMP/futility/LMR/LMP,
   +21.74 Elo; `groupB`: history/SEE/lazy/aspiration/q-delta/`corr_gain=18`/`Q_MARGIN=31`,
   +19.70 Elo; stacked `groupAB` beat `t12`, `groupA`, and `groupB` directly),
   hardcoded cleanly into `search.c`, `eval.c`, and `correction.h` (`corr_gain=18`
   via shift-add `((c<<4)+(c<<1))>>4`, zero `MULS`, 0 extra RAM/disk).
4. **§13 RAM Portfolio (`1.0 MiB` TT + `512 KiB` Eval Cache + `751.1 KiB` `D37-R4` Bank):**
   - Shrinking TT from `2.0 MiB` to `1.0 MiB` cost **0 Elo** at tournament
     counts (`+4.24 [−5.64, +14.13]` across 1,024 fresh 98k pairs), freeing
     1,024 KiB of flat 68000 RAM.
   - Reinvesting that RAM into a **512 KiB Eval Cache** (`+0.694%` speed, raising
     hit rate from 23.89% to 26.97%) and a **751.1 KiB expanded `D37-R4`
     move-difference bank** (`3,216` precomputed `W[to] − W[from]` vectors,
     `reach = {0, 2, 2, 4, 4, 3, 1}`, collision-free greedy packing with
     `EDGE_WIDTH = 3983`, `EDGE_DIRECTORY = 12190`, wired into both
     `nnue_apply_both_m68k` and `n1_sync`) added a further **+4.65% bit-exact
     68000 speed** on identical 3.5 search trees.
5. **§19 Raw DEFLATE `CODE 2` Loader + Fast Boot Optimization:**
   - Compresses `CODE 2` with raw DEFLATE (unpacked at boot by a tiny C
     inflater in `CODE 1`) alongside Astra's `packed1` delayed mailbox
     publication, recovering **24,064 bytes (23.5 KiB)** of free HFS space on
     the 800 KiB System 6.0.8 boot floppy (up from 512 bytes in 3.4).
   - Compiling boot-only unpackers (`rice_unpack`, `nnue_init`, `init_edges`) at
     `-O2`, using 16×16→32 `muls.w` in LUT init, and skipping redundant boot BSS
     zeroing brought cold boot to **1,993 ticks (JIT) / 1,997 ticks (interp)**
     — well below the 2,400-tick ceiling and faster than both 3.4 and Astra.
6. **Why §22 Pawn-King Residual (`pk_shallow(64, 0)`) was excluded:**
   - Although `pk_shallow` was a real neural accuracy win at equal nodes
     (**+13.24 [−2.14, +28.67]** on 512 fresh pairs over `groupAB`; **+69.80
     [+54.26, +85.62]** stacked over 3.4), a full verified 68000 port
     (`v35_pk`, biased-SWAR-16 `pk_accum_swar_m68k` + 16K×8 B STM-shared PK
     cache, 299/299 JIT + 51/51 interp bit-exact) measured **423.58 counts/s**
     on the 248-search suite vs **495.25 counts/s** without PK (**−14.47%
     speed**, ≈ −28 to −30 Elo clock penalty) due to middlegame pawn-move cache
     misses. Dropping PK and spending the freed RAM on `D37-R4` reached
     **499.59 counts/s**, strictly dominating `v35_pk` on real 68000 clock.

### Hardware verification summary (`v35_d37r4_p22`)

| Gate | Measured result | Constraint / 3.4 reference |
|:--|:--|:--|
| Full 248-search JIT throughput (`20,455,510` counts) | **2,456,697 ticks (499.59 counts/s)** | **+13.91%** vs 3.4 (`2,798,430` / `438.8`) |
| Suite breakdown (`ordinary` / `late` / `second`) | `732,391` / `936,561` / `787,745` ticks | Beats Astra P20+P21 on all 3 suites |
| 16-pos JIT panel | `158,051` ticks (`538.01` counts/s) | vs `v35_pk` `188,011` (`452.28` counts/s) |
| Bit-exact host/guest parity | **299/299 JIT + 51/51 strict interp** | 0 mismatches |
| Perft | **11/11 host + 3/3 JIT + 3/3 interp** | 0 mismatches |
| Cold boot to `READY` | **1,993 ticks (JIT) / 1,997 ticks (interp)** | ≤ 2,400 ticks (3.4: 2,160) |
| Post-window heap (`MEMDIAG`) | `FreeMem = 211,626 B`, **`MaxBlock = 192,150 B`** | > 122,880 B (3.4 `MaxBlock`: 128,850 B) |
| Memory layout | `1.0 MiB` TT + `512 KiB` EC + `751.1 KiB` D37-R4 (`accel_mask = 3`) | 4 MiB Mac Plus |
| 800 KiB System 6.0.8 floppy | `132,849 B / 157,184 B` (**24,064 B free**) | 3.4 had 512 B free |

### Frozen artifacts

| Artifact | Path | SHA-256 |
|:--|:--|:--|
| Heracles 3.5 boot disk (800 KiB) | `heracles/build/v35/final/Heracles-3.5.dsk` | `81cf8f2be08aeb80d3abf894d548206aae69106abfb103b0b58fb7d76aec56a0` |
| Disk Copy 4.2 image (`0xD00D0FF8`) | `heracles/build/v35/final/Heracles-3.5.dc42` | `75dc94f8660af178afdf8b5d172a27b6c7ec9a447a97c413a08694aaf869b170` |
| Standalone source archive | `heracles/build/v35/final/Heracles-3.5-source.tar.gz` | `e657e3b3bbbd9c88e86850b493b6bcd3ad48682892f8ad1573d091ec97898d34` |
| 2,400-game PGN (`3.5 vs 3.3`) | `heracles/build/v35/final/Heracles-3.5-vs-3.3.pgn` | `22b35b1253d0ef30f4de0432974fbb9ed16906379e4dcc0bd3460578fa126a94` |
| MacBinary II app (`132,992 B`) | `heracles/build/v35/mac_build/v35_d37r4_p22/heracles/build/Heracles.bin` | `115cde1acf0ff6fc005d233e90687db7cc64a563538943a39c8564e1e96f00ed` |
| Linux UCI (`Heracles 3.5`) | `heracles/build/v35/final/uci` | `d1272802fc0d2475852ddae1dd5360a438765a51dbc6c52d2757a52d813da908` |
| Host 1.0 MiB TT replay probe | `heracles/build/v35/final/probe` | `cbd8c4aee1a47426501d1083f30877db2d8c5b619258b3d5d83b5c5e48d6429f` |
| Original Heracles 3.3 disk | `heracles/build/v33/Heracles-3.3.dsk` | `1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe` |

## Build and audit commands

Build the Linux UCI directly from the standalone source archive:

```bash
tar -xzf heracles/build/v35/final/Heracles-3.5-source.tar.gz -C /tmp/heracles-3.5-src
cd /tmp/heracles-3.5-src/heracles-3.5/engine
gcc -O3 -Wall -Wextra -std=c99 -DHERACLES_V33 -DC3=3 -DQ_MARGIN=31 \
  engine_unity.c uci.c -o heracles_uci
./heracles_uci perft
```

Rebuild and verify the Mac Plus disk and run the archived match audit:

```bash
py=/home/corban/chessmaster/.venv/bin/python
"$py" -B heracles/review/measurement/v35/mac_build/build_v35.py --arm v35_d37r4_p22
"$py" -B heracles/review/measurement/v35/mac_build/verify_v35.py --arm v35_d37r4_p22 --full
"$py" -B heracles/review/measurement/v35/final/freeze35.py
"$py" -B heracles/review/measurement/v35/final/audit35.py --moves
```
