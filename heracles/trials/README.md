# Heracles architecture experiments

*Since 2026-12-25 `heracles/engine/` and `heracles/mac/` hold Heracles 3.6. These experiments start from the older source: check out commit `bb20b45` to run them.*

[Results and decision record](../../reports/Heracles%20architecture%20trials.md) ·
[Original plan](../../reports/Heracles%20final%20architecture%20push.md) ·
[Build identities](golden/builds.json)

Run from the repository root. Each build name creates a **new** directory under
`heracles/build/push/`, including its own sources, headers, flags, `uci`, log and
manifest. With `--mac`, the boot image is `NAME/mac.dsk`, and the MacBinary
application is `NAME/heracles/build/Heracles.bin`. Use a fresh name for each build.

| Recipe | What to compare |
|---|---|
| `Bsafe` | Default source semantics. Repaired history, full keys, FE, original book. |
| `Sprint` | Twofold dependency certificate (`TT_PROOF=2`), its 68000 implementation (`FAST_PROOF`), lossless forest book, FE. |
| `SprintAD` | Same as Sprint, with the frozen ADfull readout. |

**Use `SprintAD` for exact optimization work.** It scored 56.51% against Bsafe
and 46.35% against shipped 3.2 (`S`, `be3baf421f195e95f06735389a8c5ca48971d24e`).
Neither experimental package qualified for the blind or final decks. `Bcheck`
in older logs predates the en passant register repair.

## Rebuild and check

Use GCC, Python 3.10+ with assertions enabled, and NumPy on a little-endian host.
The host checks use the bundled fixtures. No teacher, PGN download, ROM, training
corpus or match directory is required.

```sh
sha256sum -c heracles/trials/golden/sources.sha256
make -C heracles/engine regression perft
python3 heracles/trials/handoff.py build SprintAD local-head
python3 heracles/trials/handoff.py check SprintAD local-head
python3 heracles/trials/evidence.py
```

The optional guest path needs Podman, Retro68, an 800 KiB System 6 base
(`SYS6_BASE` in `heracles/mac/build_mac.sh`), `./maxplus` and a Plus ROM
at `ROM_DEFAULT` in `heracles/match/mac_driver.py`. `verify` is for an exact
rebuild on the pinned toolchain. It checks source integrity, model and book
headers, host executable, installed space and the full application resource
fork. MacBinary dates, CRC and HFS timestamps can change on rebuild.

```sh
python3 heracles/trials/handoff.py build SprintAD local-mac --mac
python3 heracles/trials/handoff.py verify SprintAD local-mac
python3 heracles/trials/handoff.py check SprintAD local-mac --mac
python3 heracles/trials/reference.py local-mac --against SprintAD --late --interp
python3 heracles/trials/traffic.py local-mac --against SprintAD --mac
python3 heracles/trials/pcmix.py local-mac --against SprintAD
```

For a rewrite, build under another name and run **`check`** against the intended
recipe. `reference.py NAME --against SprintAD --late` runs just the search
comparison; add `--host` for the C path only. The host reference records each
completed iteration as `depth:score:counts:move_hex`, followed by the actual
submission `move_uci score completed_depth counts`. An interrupted search can
change move without completing another depth. The guest must agree on all four
submission fields. Time is measured separately, never used to excuse a
fixed-work difference. `--interp` checks the guest directly against the frozen
submissions using Max Plus's interpreter, without relaxed JIT options.

* 32 cold positions and eight three-turn sequences use 102,400 counts per
  decision. A FEN resets state, `+move` plays a real move, `?` searches the
  current position, and `!` followed by the starting FEN resets without searching.
* 17 special decisions at each of 64, 1,024 and 16,384 counts include early
  interruptions, repetition, collision witnesses, checks, promotion and EP.
* `golden/late.json` stores 32 complete move histories. The final five plies
  locate the three decisions on each line. Replay intervening moves even if
  the engine would play differently.
* `check` also runs targeted regressions, 11 host perfts, all 5,100 book tuples,
  Best and eight seeded Varied probes on 300 starts, 98,304 LUT words and
  1,024 scalar vs packed evaluation cases. `--mac` adds three guest perfts,
  routed evaluation parity and booted memory/observed stack checks.
* `traffic.py` infers QA128 loads from synchronized accumulators; `pcmix.py`
  samples guest PCs via `PROFWAIT` and maps the linked `.code00002` function
  ranges using host `nm` and `readelf`. Compare ordinary guest ticks for speed.
  Both diagnostics check the decisions they measure.

For the optional clock diagnostic build with `--mac -DHERACLES_TIMING`, then
run `clock.py NAME` with python-chess installed. `--settle` inserts two idle
seconds after setting the board. Timing builds use mailbox v2 and have a
different binary identity.

### Toolchain and machine

The reference host was x86-64 Linux with GCC 14.2.1; isolated builds compile
`engine_unity.c` and `uci.c` at `-O3 -std=c99`. The regular developer Makefile
uses separate translation units. The guest uses Retro68 GCC 16.1.0,
`-m68000`, no coprocessor, the [build options](../mac/CMakeLists.txt), and the recipe definitions in
`golden/builds.json`. The following SHA-256 values identify the local inputs.
`build_mac.sh` uses the local `ghcr.io/autc04/retro68` tag; check its digest.

| Input | SHA-256 |
|---|---|
| Retro68 container | `4209fcd19d391ea8b5323f8e74453ec4e12f8e1c1b496070e77b009c43e70096` |
| System 6 base | `94a2dffed2b9a7fdb0e053461a38c1ef5ae4a4e34f30341078c63d4b2d4a4ee0` |
| Plus ROM | `dd908e2b65772a6b1f0c859c24e9a0d3dcde17b1c6a24f4abd8955846d7895e7` |
| Max Plus | `27de9d7ea60c2cdc563c4cc5924803f7bc1302cfee590518334ce83095da23c3` |

`sources.sha256` covers the portable engine, Mac sources, trial tools, golden
fixtures, game driver and 300-start probe file before the first build. These 78
files alone reproduced the SprintAD host binary, all host checks and the
selection decision in an empty directory. The isolated build manifest also
hashes the generated headers after substitution.

### SprintAD allocation on a 4 MiB Plus

| Area | Bytes | Layout |
|---|---:|---|
| TT (`NewPtr`) | 1,572,864 | 65,536 × 2 × 12. Require the full allocation at boot. |
| Eval cache | 786,432 | 65,536 × 2 × 6. The two caches total 2,304 KiB. |
| Expanded L0 and readout | 73,728 + 196,608 | 12 × 64 × 24 longs; 8 × 48 × 128 × 2 words. |
| Accumulators and certificates | 14,144 + 128 | 68 slots × 208; 64 search plies × 2. |
| Search context | 115,390 | Includes move, score, killer, counter and history arrays. |
| Board and piece-square table | 3,530 + 16,384 | 512 history slots, 20-byte undo records on the stack. |
| KPK | 24,576 | Expanded bitbase. |
| Forest | 35,700 + 10,200 + 512 | Tuples, group links, bucket heads; allocated even when OFF. |

These are selected symbols from `nm -Sn` on `Heracles.code.bin.gdb`. All
the listed static areas are **included** in `.bss` (1,288,296 bytes); the
TT is separate. The allocator reserves 192 KiB beyond the requested TT.
On the 32-position resource check the smallest free zone was 952,164 bytes,
with 42,144 bytes before the deepest observed stack write in a 57,344-byte
region. Those are observations, not worst-case guarantees. The installed
819,200-byte System 6 disk had 10,240 bytes free.

## Contracts for generated code

* `integer.py` reconstructs the canonical Huffman stream and input codebook
  from `engine/nnue_data.h`. AD replaces only W1, B1 and the four residual
  bytes per row via `golden/AD.json`. Preserve the two mirrored views, us
  before them, bucket mapping and signed SWAR borrow. Each packed pair
  addresses 128 cells × two signed words, at offsets `4q + {0,2}`. W0 uses
  nearest code to 128 times the float, ties higher. B0 uses scale 128;
  W1/B1 use 10,048, nearest-even and clipping to ±30,000. The frozen
  integer arrays are authoritative. The largest absolute bias plus the
  33 largest feature magnitudes in one lane is 6,354 (limit 8,191).
* Clamp `q` to 0…127. Combine `W1*q*q` with the linearly interpolated residual
  scaled by 16,384, then round **once** to nearest with ties away from zero.
  Knots at 0,16,32,64,96,128 have zero endpoints. Zero addresses must read
  zero. Sum the signed words and B1 in 32 bits, arithmetic shift by four,
  add side-to-move material `{94,338,353,518,981}` once and retain endgame
  routing/scaling. In packed arithmetic the low lane may borrow from high.
  Arithmetic `>>4` floors negative sums.
* Two 12-byte TT entries per set, 65,536 sets. Both store and probe use all
  48 position bits at full size. Smaller fallback tables cannot provide score
  evidence. The separate two-way eval cache uses six-byte entries, raw zero
  tag always misses. Do not change replacement, promotion or clearing when
  measuring an exact rewrite.
* The certificate in `engine/tt.c` describes **score evidence**. A denied
  entry can still order a validated move. `trials/proofcheck.h` implements the
  large host shadow (`-DAUDIT_PROOF`); `graft.py` includes a deliberately
  invalid comparison for attribution only. `FAST_PROOF` must match the C
  rules, including pass boundaries and reset-only propagation.
* Preserve node accounting (including AB → q), 64-count stop checks, move
  ordering, history, clock and partial-iteration policy. `difference.py`
  and `node_view.h` support locating the first divergent node.

### Clock and match state

The Max Plus guest used clock scale 0.95 with `--core jit --relax-slice
--no-align-check --idle-skip --hle`. Start a fresh emulator per player
per game, restore the boot snapshot, request new game and replay the ten
prescribed moves from start. Keep all subsequent search and history state.
Book off (`max_nodes=0` with nonzero tick limits), no pondering. The five
imposed moves per side count toward the first 40, at zero charge.

At 432,000 ticks per period use `pairs.py:limits`: reserve `min(R>>4,120)`
from the remaining balance R, divide usable ticks by `moves_left+2` for the
soft allocation, and cap hard at twice soft or 60% of usable, whichever is
smaller. Apply the low-clock floors and reserve in `limits` before sending
the command. Search adjusts soft internally. Charge the low-memory Ticks
delta from dispatch through idle **once**, flag at zero before crediting
another period, carry the balance. Check claims on the referee board with
`claim_draw=True`. Draw after 400 searched plies and report caps as losses
in a separate sensitivity calculation.

## Where the evidence lives

`evidence.py` recomputes the paired scores, standard errors, common-opening
choice and censored work comparison from `golden/matches.json` and the traces.
`white_black` records each engine-0 result as White then Black; `quarters`
is their sum in half-point units. The compact record includes checksums of
the full audited games, clock summaries, teacher totals and phase diagnostics.
`python3 heracles/trials/evidence.py --intervals` additionally recomputes
the paired t and six-ply cluster intervals (requires NumPy, SciPy and
python-chess). Export used `--export` once, after all match audits and host
replays. The ordinary command is read-only.

The following stages additionally use machine-local data in `heracles/build/push/`:

| Tools | Purpose |
|---|---|
| `decks.py`, `campaign.py`, `replay.c` | Frozen sources and splits; modes 0 screen, 1 mine, 2 interior intervention, 3 one retry. |
| `judge.py`, `fit.py`, `head.c`, `refresh.py` | Serialized label ledger, head-only factorial fits and one frontier refresh. `anchors.raw` uses the 108-byte `integer.ROW` format. |
| `grade.py`, `deadline.py`, `promotion.py`, `diagnostics.py` | Signed move differences, paired time transfers, bounded verifier, model diagnostics. |
| `forest.py --check NAME` | Compare all tuples and 11,177 boards to the archived S using the local d13 book cache. |
| `pairs.py`, `analyze.py`, `parity.py`, `phases.py` | Paired games, full legality and clock audit, independent host replay, fixed-ply WDL and Syzygy post-mortems. |

The match manifests pin the original driver, binaries and input paths.
`analyze.py select-fe select-ad` recomputes the common-opponent comparison;
`analyze.py increment` audits the comparison against Bsafe. `phases.py` uses
Stockfish 19 **at depth 15**; `sf15` in the data denotes depth. The games
themselves use no teacher or tablebase adjudication.
