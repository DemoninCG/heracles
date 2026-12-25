# Heracles 3.6 candidate on the Macintosh Plus and II · 24 December 2026

*Note (2026-12-25 cleanup): `heracles/build/fast35/final33/mac.dsk` was removed after the engine was locked in as [`heracles/releases/3.6/Heracles-3.6.dsk`](../../heracles/releases/3.6/Heracles-3.6.dsk) (identical engine except for the version byte `3.5` → `3.6`).*

**The 800 KiB floppy boots straight into a playable game on both emulated Macs.** Use a 4 MiB Plus or a 4 or 8 MiB Macintosh II with the revision B ROM. These are the configurations verified here. No physical Mac was tested.

I used private copies of `heracles/build/fast35/final33/mac.dsk` as the only disk, with the System 6.0.8 installation already on it. The [candidate manifest](../../heracles/review/measurement/v35/speed/final33/evidence/engine.json) identifies `swift` commit `749effc`, still labelled **3.5** on screen. The source disk matched SHA-256 `0bf57f762717dcb8451fafc274a191b717cd438db3703b2909a3a60b083bbb5b` before and after the tests.

## Mouse play

I clicked **f3** and saw `e7e5 bk` from the opening book. After **g4**, Heracles searched 57 nodes, played `d8h4` and displayed “Checkmate! Black wins”. I clicked **New Game**, then played **1.f3 e5 2.a3** to force a normal search at the default three-second setting. All four configurations chose **2…d5** and returned control to White. The board, status and last move matched pixel for pixel. No mailbox commands were used to enter these moves.

| Emulator | Machine | Mate | Timed reply: depth / displayed nodes |
|---|---|---|---|
| Stock MAME 0.277 | Plus, 4 MiB | [Qh4#](screens/mame-plus-mate.png) | [5 / 2,646](screens/mame-plus-timed.png) |
| Headless Mini vMac 37.03 | Plus, 4 MiB | [Qh4#](screens/mini-plus-mate.png) | [4 / 2,304](screens/mini-plus-timed.png) |
| Stock MAME 0.277 | II, 4 and 8 MiB | [Qh4#](screens/mame-ii-mate.png) | [6 / 9,984](screens/mame-ii-timed.png) |
| Headless Mini vMac 37.03 | II, 8 MiB | [Qh4#](screens/mini-ii-mate.png) | [5 / 2,646](screens/mini-ii-timed.png) |

The Plus uses ROM `4D1F8172` and a 512×342 screen. The II uses `9779D2C4` and a 640×480 screen. The window remains at its Plus size. Mini vMac ran at nominal speed with `CM_RTE_STRICT=1`, disabling the [Chessmaster exception workaround](../../../chessmaster/tools/minivmac_headless_ii/minivmac37.03_rte_tolerant_ii.patch). All successful launches allocated the full 1 MiB transposition table.

**Limits on MAME's `macii`:**

- The [1 MiB test](screens/mame-ii-1mb.png) never reached a playable board, and [2 MiB](screens/mame-ii-2mb.png) landed in Finder. Neither showed an initialized mailbox at the boot check. I checked the screen again at about 113 emulated seconds.
- With 4 MiB and the original revision A ROM (`97851DB6`), the engine initialized and passed the three move-generation checks and search 12, but the [screen was black](screens/rev-a-board.png). Using the same default `mdc824` video card and a plain System 6.0.8 floppy **without Heracles**, `CurApName` at `$910` identified Finder under both ROMs. [Revision A](screens/rev-a-plain.png) was black throughout the control; [revision B](screens/rev-b-plain.png) showed Finder. The display problem also occurs independently of Heracles. Playability with revision A remains unverified.

## Engine checks

The built-in RAM mailbox returned the expected legal move counts three plies deep: **8,902** from the initial position, **97,862** from Kiwipete and **2,812** from the rook endgame in [check.py](check.py). For four longer searches I reset the game before each position and turned off the opening book. Each emulator matched [Max Plus](../../heracles/review/measurement/v35/speed/results/swift_jit_bench.json) on best move, score, completed depth and **102,400 counts** per position.

Guest ticks for the [ordinary suite](../../heracles/review/measurement/v35/speed/results/suites-x1.json), in run order:

| Position | Move | Score (cp) | Depth | Max Plus 0.95 | Max Plus 1.00 | MAME Plus | MAME II 8 MiB | Mini Plus | Mini II |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 12 | a4a5 | +374 | 11 | 7,346 | 6,976 | 6,985 | 1,856 | 8,404 | 4,206 |
| 0 | b4d5 | 0 | 17 | 4,194 | 3,983 | 3,989 | 1,062 | 4,830 | 2,417 |
| 18 | b4c3 | +84 | 11 | 8,555 | 8,124 | 8,200 | 2,183 | 9,855 | 4,935 |
| 27 | b8d7 | −2 | 12 | 8,621 | 8,187 | 8,253 | 2,185 | 9,908 | 4,958 |
| **Total** | | | | **28,716** | **27,270** | **27,427** | **7,286** | **32,997** | **16,516** |
| **Counts/s** | | | | **856** | **901** | **896** | **3,373** | **745** | **1,488** |

Rates use `60 × 409,600 / total ticks`. The isolated 4 MiB MAME II run took 1,857, 1,062, 2,187 and 2,187 ticks (7,293 total, **3,370 counts/s**). The Plus-to-II gain was **3.76× in MAME** at either memory size and **2.00× in Mini vMac**.

I reran Max Plus JIT at both clock settings. At the match setting (0.95), its throughput fell between the two other Plus emulators. At 1.00 it was within 0.6% of MAME on these positions. These comparisons measure work per guest second; they provide no calibration against a physical Plus or II.

## Rating estimate at 40 moves in two hours

Chessmaster 2000 at level 6 scored a fitted **[1786 on the Plus](../../../chessmaster/docs/CM2000_Mac_L6_Result_01Dec2026.md)** and **[1898 on the II](../../../chessmaster/docs/CM2000_MacII_L6_Result_06Dec2026.md)**, 150 games each on nominal Mini vMac against the same historical pool. The first 40 replies averaged 171.9 and 170.4 seconds respectively. The comparison uses the same rating scale throughout:

**2600 provisional Heracles Plus + (1898 − 1786) = 2712 projected on the II.**

The separate 95% intervals were 1710–1858 and 1845–1952 before shared scale uncertainty. Chessmaster's II games used the exception workaround. The size of its gain need not transfer to Heracles. Applying the [Heracles model for diminishing returns](../Heracles%20on%20the%20Pentium%20Pro/heracles.md#L62) to the two within-emulator speed ratios gives about **2651** and **2692**, respectively for Mini vMac and MAME, if each Plus is assigned 2600. These are sensitivity examples. No Mac II rating match was played.

## Reproduction

With the existing local ROMs, headless builds and sibling `chessmaster` checkout, run from the Heracles repository root:

```sh
../chessmaster/.venv/bin/python -B research_notes/mac_compatibility/check.py mame-plus
../chessmaster/.venv/bin/python -B research_notes/mac_compatibility/check.py mini-plus
../chessmaster/.venv/bin/python -B research_notes/mac_compatibility/check.py mame-ii --ram 4
../chessmaster/.venv/bin/python -B research_notes/mac_compatibility/check.py mame-ii --ram 8
../chessmaster/.venv/bin/python -B research_notes/mac_compatibility/check.py mini-ii
```

The script prints its temporary directory. It checks the board and reply against the saved Plus screenshots, excluding variable timing and depth fields. Use `--only play` for mouse input or `--only engine` for the mailbox checks. MAME II also supports `--ram 1`, `--ram 2` and `--rev-a` to reproduce the limitations above.

**Autosave:** The original sibling Mac II launcher inherited MAME's global autosave setting and overwrote `~/.mame/sta/macii/auto.sta` during the initial tests. I found no backup. Two plain-system controls resumed a previous session and were discarded. The script now disables autosave and isolates the state directory. The boot, display and plain-system controls were repeated from cold starts.
