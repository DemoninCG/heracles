# Heracles 3.4 · locked H112

*Moved on 2026-12-25: the release files named below as `heracles/build/v34/final/` are now in `heracles/releases/3.4/` (the PGN compressed).*

[Engine manifest](evidence/engine.json) · [source delta](evidence/engine.patch.gz) ·
[self-play plan](plan.md) · [match identities](evidence/pins.json)

**The decided engine is `W112_s2-loop-p1-joined`, seed 2.** The Mac
banner and UCI name now read **Heracles 3.4**. The tournament image is
`heracles/build/v34/final/Heracles-3.4.dsk`; `uci` in the same directory
is its Linux reference. Use the [source restore](#restore-the-engine)
below to build this version from the 3.3 revision.

Also in that build directory:

* `Heracles-3.4.dc42` wraps the same tested bytes for Apple Disk Copy
  4.2. The 819,284-byte image has data checksum `0xD8CA8BB4`.
* `Heracles-3.4-source.tar.gz` contains the standalone sources, manifest
  and `BUILD.txt`. Unpacking and compiling it reproduced the UCI hash.
* `Heracles-3.4-vs-3.3.pgn` contains all 2,400 games. Reading it back
  reproduced the opening positions, colors, results and all 347,606
  moves in the [turn log](evidence/clock.jsonl.gz).

## 3.4 vs released 3.3

[Result](evidence/clock.json) · [complete turn log](evidence/clock.jsonl.gz) ·
[C replay](evidence/stops.json) · [independent audit and PGN export](audit34.py)

**Heracles 3.4 scored 63.31% against released 3.3, gaining +94.8
self-play Elo (paired 95% interval: +84.1 to +105.7).** It won with
both colors at cyclic 40 moves in two hours on Max Plus. The result
includes the cost of the wider evaluation on the 7.8336 MHz 68000.
It measures the two complete players against one another. The
[external rating for 3.3](../../method/v33/README.md) comes from
games against other opponents; this match does not establish one for 3.4.

| 3.4 playing | Wins | Draws | Losses | Points | Score |
|:--|--:|--:|--:|--:|--:|
| White | 578 | 426 | 196 | 791 / 1,200 | 65.92% |
| Black | 476 | 505 | 219 | 728½ / 1,200 | 60.71% |
| **Both** | **1,054** | **931** | **415** | **1,519½ / 2,400** | **63.31%** |

3.4 won **632** opening pairs, tied **381** and lost **187**. It scored
0, ½, 1, 1½ and 2 points in **32 / 155 / 381 / 406 / 226** pairs
respectively. The 95% score interval was **61.87–64.76%**, using the
sample standard deviation of the 1,200 pair means. The two-sided
paired sign-flip test gives p = 1.001 × 10⁻⁶².

All 1,469 decisive games ended in checkmate. The draws were 669
repetitions, 133 fifty-move claims, 110 for insufficient material,
seven stalemates and 12 at the 400-ply cap. Scoring every capped game
as a loss for 3.4 gives **+92.9 [+82.2, +103.9]**; as a win,
**+96.7 [+85.9, +107.7]**.

### Clock and replay

| Measured in the games | 3.4 | 3.3 |
|:--|--:|--:|
| Turns | 173,968 | 173,638 |
| Charged time (60 Hz ticks) | 1,890,701,635 | 1,907,302,245 |
| Search counts | 14,091,106,049 | 18,050,549,827 |
| Counts/s | 447.2 | 567.8 |
| Mean completed depth | 12.35 | 14.20 |
| Hard search stops | 13,977 | 18,230 |

3.4 used **99.13% of 3.3's time** and searched **21.94% fewer counts**.
Neither player flagged or made an illegal move. The clock audit
reconstructed each balance, move and result. The two C engines replayed
all **347,606 submissions** at their recorded stops and matched the Mac
move, score, completed depth and count every time. This satisfies all
three [confirmation criteria](plan.md#match).

### Match design

The [direct test](match34.py) fixed the engine choice, [two disk hashes](evidence/pins.json)
and openings before play. Both guests booted fresh for each game.
Play started at move nine with eight free moves counting toward the
first period. No book, pondering, tablebases, count limit or score
adjudication. Each opening was played with colors reversed.

The two 600-pair blocks formed one fixed test. The scores were
783½/1,200 (65.29%) and 736/1,200 (61.33%). Each of the 1,200 starts occurs
only once among all 34,700 public FENs under the [exclusion key](../../../../trials/decks.py).
None overlaps [previous match panels](../../w2/evidence/panels.json),
the 192 P1 fit positions or the fixed-work timing suites. This checks
starting positions; later transpositions are possible.

## What is frozen

* [I1 search](../README.md#i1--the-combined-player): continuation ordering,
  singular extensions, main-search correction and the 32 cp parent
  shortcut, with K90T8 and ALPHARED1.
* [W3 H112](../../w2/extension.md#h112-vs-h64--cyclic-402): BIG20 seed 2,
  full QA128 precision, 65,845-byte lossless network. The width
  comparison used the original lane order against H64.
* [S3](../../../../soft/README.md#width-transfer-and-costs),
  [P1 lane rematching](../../architecture/wide_pairs/results.md) and
  [N1](../../../../soft/next/README.md#measured-player-results):
  the selected layout with the joined update/readout and tactical
  scoring/first choice. Together they raised throughput 3.506% over
  the original W3 H112 on identical work. On the three timing suites
  the final engine ran at 438.8 counts/s versus 570.7 for 3.3.

The [N1 qualification](../../../../soft/next/evidence/W112_s2-loop-p1-joined.json)
found 217,606 free heap bytes and at least 33,552 untouched stack bytes.
Both cores had the 2 MiB TT by tick 2,160; the evaluation cache is
256 KiB. The resource fork occupies 156,507 bytes, leaving one free
512-byte block on the 800 KiB System 6 disk.

After restoring the five HFS dates the **only** changed disk byte
from the N1 control is offset 814,027, ASCII `3` → `4`. The reference
search probe is identical. The Linux UCI differs in its version string
and ELF build ID. A second build from the single archived delta
reproduced all 38 source files, the executable, resource fork and full
disk. The stamped build passed 11 host perfts and three Mac perfts on
each of the JIT and interpreter cores.

| Artifact | SHA-256 |
|:--|:--|
| Heracles 3.4 disk | `febb4aee87419382bfeeb50a42775c86081f5e52400714f4d55ae7906c4b5c2e` |
| Disk Copy 4.2 image | `3ebd5180ced027aaa4afdea2e63210db87aa6aec2f850963bad1e7c17b882812` |
| Source archive | `3027933a5ca90d17e48c1529360fff3eb2b8772321a64b8d68eb228970c051cc` |
| 2,400-game PGN | `96cd618f1702c8450f58b33437fd018d52b132b1752a93b81f10f9c8c8368b2e` |
| Mac resource fork | `5bfac2ad7f2ab7b054b0ef7fc160fa1d2b3e429e29cb35c42b8a38df45208e89` |
| Linux UCI | `2445f20a8b178b63f4695c6df5d62da93f2d11c082f031d73635a71a72f2820d` |
| Original Heracles 3.3 disk | `1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe` |

## Restore the engine

From the repository root use Git, Python 3.12+ and release revision
`ff127dd89b762efc6fc463b621bb72fa9ae68870`. The destination must be
empty. [Extraction](engine34.py) verifies the source file inventory and
hashes. It needs no previous build, training data or experiment trees.

```bash
f=heracles/review/measurement/v34/final
python3 -B "$f/engine34.py" heracles/build/src-3.4
cd heracles/build/src-3.4/heracles/engine
gcc -O3 -Wall -Wextra -std=c99 -DHERACLES_V33 -DC3=3 -DQ_MARGIN=32 \
  engine_unity.c uci.c -o heracles_uci
./heracles_uci perft
```

`HERACLES_V33` is the inherited compile switch for the head and
ALPHARED1. All three flags are required. For Retro68 pass the same
three flags via `HERACLES_CFLAGS` to the restored `mac/build_mac.sh`.
The [guarded rebuild](build34.py) additionally restores the dates and
checks the full disk hash.

## Reproduce the comparison

Use the [research machine setup](../README.md#reproduction-on-the-research-machine)
and [N1 prerequisites](../../../../soft/next/README.md#reproduction).
The [runner](match34.py) verifies both builds, probes, the 3.3 disk,
ROM, emulator, referee, start deck and clock rules. It resumes complete
pairs by original line number. The [referee](../../method/v33/rt_match.py)
boots both guests afresh per leg. [Clock reconstruction](../clock_audit.py)
and [C replay](../stops.py) run before the result is archived.

```bash
f=heracles/review/measurement/v34/final
py=/home/corban/chessmaster/.venv/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
small() {
  powerprofilesctl launch -p power-saver -r 'Heracles 3.4' -- nice -n 15 \
    "$py" -B heracles/recursive/caller/guard.py "$f/$1" "${@:2}"
}
small build34.py
small build34.py rebuild
powerprofilesctl launch -p power-saver -r '3.4 vs 3.3' -- "$py" -B \
  heracles/review/measurement/throughput/mguard.py 1200 \
  heracles/build/v34/final/clock.tsv "$py" -B "$f/match34.py"
```

For [independent analysis](audit34.py) of the archived match, use
`python3 -B heracles/review/measurement/v34/final/audit34.py`. With
python-chess installed, `--moves` also checks all move and clock
records; `--pgn NEW_FILE.pgn` includes that check and exports both
legs starting from the actual move-nine FEN.
