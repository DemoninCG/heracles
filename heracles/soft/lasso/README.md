# L1–L2 · AI-guided joins in move making and rollback

[Plan and later amendments](plan.md) · [ledger with prompts, credit and failures](ledger.md)
· [evidence](evidence/hashes.json) · [N1 controls](../next/README.md)

**Use `joint-compact` for integration.** The AI-assisted changes to
attack detection and rollback raised full-search throughput **2.278%
on H64 and 1.936% on H112** over N1. About two thirds of the saved
ticks were also available to the two deterministic controls together.
The remaining gain over those controls was **0.774% and 0.660%**.
[Extract either player](#source-extraction).

The useful unit was a group of routines. A private attack scanner can
reuse the registers already saved by the move maker. On rejection, a
different entry into undo can reuse the *decoded move* and the same
saved registers. Both changes improve the whole player. The earlier
[automatic local passes](../next/README.md#automatic-passes) each
saved less than 0.08% of their panel ticks.

## What the pilot measured

All measurements are on private restores of N1 `p1-joined`, with the
incumbent search policy, model and layout for that width. The target is
the 7.8336 MHz MC68000, System 6, 4 MiB Macintosh Plus in Max Plus. A
tick is approximately 123,728 clocks. Compare within a width. The rule
was ≥0.2% fewer aggregate ticks **and** strictly fewer ticks on all
three timed subsets, then the same test on full suites. Throughput is
`old ticks / new ticks − 1`. These are fixed-work comparisons, not Elo
measurements.

Nine stateless requests tested how much freedom to give an author, what
to ask next and who should choose the group. The operator supplied the
regions, live values, cost counts, existing assembly, controls, ports
and counterexamples. The authors did not see the games or use tools.
The samples are related and tiny. A faster program is a result about
that program, not an estimate of the average benefit of a permission
level. [Packets and latency](ledger.md#setup-and-attribution).

## Full suites

56 ordinary, 96 late and 96 second searches count toward time.
The other 51 searches check behavior only. Timed node totals are
20,464,839 at H64 and 20,465,055 at H112.

| Width and implementation | Ordinary | Late | Second | Total ticks | Throughput vs N1 |
|:--|--:|--:|--:|--:|--:|
| [H64 N1](../next/evidence/W64_s2-unroll-p1-joined.json) | 702,472 | 958,522 | 757,918 | 2,418,912 | — |
| [H64 allocation](evidence/W64_s2-unroll-alloc.json) | 695,341 | 944,339 | 749,146 | 2,388,826 | +1.25945% |
| [H64 scanner](evidence/W64_s2-unroll-repair.json) | 692,955 | 939,717 | 746,130 | 2,378,802 | +1.68614% |
| [H64 both controls](evidence/W64_s2-unroll-alloc-shared.json) | 694,535 | 941,428 | 747,376 | 2,383,339 | +1.49257% |
| [H64 scanner + rollback](evidence/W64_s2-unroll-joint-compact.json) | 690,078 | 933,146 | 741,818 | **2,365,042** | **+2.27776%** |
| [H112 N1](../next/evidence/W112_s2-loop-p1-joined.json) | 819,419 | 1,094,795 | 884,216 | 2,798,430 | — |
| [H112 allocation](evidence/W112_s2-loop-alloc.json) | 812,301 | 1,080,810 | 875,549 | 2,768,660 | +1.07525% |
| [H112 scanner](evidence/W112_s2-loop-repair.json) | 809,932 | 1,076,274 | 872,593 | 2,758,799 | +1.43653% |
| [H112 both controls](evidence/W112_s2-loop-alloc-shared.json) | 811,516 | 1,078,072 | 873,802 | 2,763,390 | +1.26801% |
| [H112 scanner + rollback](evidence/W112_s2-loop-joint-compact.json) | 807,063 | 1,069,926 | 868,289 | **2,745,278** | **+1.93612%** |

| Increment at fixed work | H64 ticks saved | H64 throughput | H112 ticks saved | H112 throughput |
|:--|--:|--:|--:|--:|
| Scanner over allocation | 10,024 | +0.42139% | 9,861 | +0.35744% |
| Joint over scanner | 13,760 | +0.58181% | 13,521 | +0.49252% |
| Joint over both controls | 18,297 | +0.77364% | 18,112 | +0.65975% |
| Joint over N1 | 53,870 | +2.27776% | 53,152 | +1.93612% |

Each comparison passed the 0.2% rule and improved all three subsets.
The [joint choice](evidence/joint.json) was frozen on H64. On H112 the
unchanged edits took 179,910 panel ticks against 183,715 for N1,
181,177 for both controls and 180,873 for the scanner alone.

The entire S3 + P1 + N1 + L1 + L2 chain improved throughput **5.26625%
over the [original H64](../../review/measurement/w2/evidence/W64_s2-unroll.json)**
and **5.51048% over the [original H112](../../review/measurement/w2/evidence/W112_s2-loop.json)**.
These are endpoint ratios at matching traces, including the separate
layout work. The [40/2 width match](../../review/measurement/w2/extension.md#h112-vs-h64--cyclic-402)
used the original players.

The excluded exposure shortcut took [2,369,671](evidence/W64_s2-unroll-cold-opt.json)
and [2,749,700](evidence/W112_s2-loop-cold-opt.json) ticks. It matched
all standard submissions and passed perft. The [extra caller test](ledger.md#the-second-request-and-the-caller-above-make)
overrules those results. Its `passes` field refers to N1's original
suite gate; the archive explicitly marks it `excluded` and offers no
extraction target for it.

## H64 development results

[All H64 builds, times, traces and diagnostics](evidence/W64_s2-unroll-panels.json)
· [H112 transfer](evidence/W112_s2-loop-panels.json).
The panel comprises 4 ordinary, 6 late and 6 second searches. Each line
starts at the same N1 baseline unless noted. Negative examples are
included to show why speed alone would pick the wrong program.

| L1: make → attack | Ticks | Saved vs N1 | Interpretation |
|:--|--:|--:|:--|
| N1 | 161,070 | — | public call |
| `reg` | 160,090 | 980 | operator register entry |
| `R` | 160,048 | 1,022 | reconnect; just 42 beyond `reg` |
| `alloc` | 158,841 | 2,229 | deterministic allocation of a private copy |
| `M` | — | — | modify internals; failed before timing |
| `F` | 158,350 | 2,720 | unrestricted; later disproved |
| `safeF` | 158,667 | 2,403 | tagged return, invalid king peel removed |
| `safeM` | 158,529 | 2,541 | inverted selector, invalid king peel removed |
| `M-opt` | 158,345 | 2,725 | `safeM` with mechanical allocation |
| **`repair`** | **158,114** | **2,956** | full-list repair with PC-indexed piece bits |
| `cold` | 158,028 | 3,042 | M + exposure test, later disproved |
| `cold-opt` | 157,879 | 3,191 | mechanical allocation, later disproved |
| `directed` | 157,993 | 3,077 | M + joint geometry/piece encoding; +606 resource bytes |
| `both` / `packed` | 157,567 | 3,503 | includes exposure; also missed the incremental gate |

**Permission alone didn't predict the winner.** R independently found
the simple control. M and F both used a false invariant supplied in
the packet. Once corrected, M beat F. The failure-directed answer
`repair` saved 727 ticks over the strongest deterministic L1 control.
The larger table in `directed` really did buy time even against `M-opt`
(352 ticks). It did not fit the joint budget. The [allocator](allocate.py)
looked at 1,632 assignments in 3.85 ms of CPU time. It did not invent
the two color-specific entries, the table or the loop.

| L2: make → rollback | Ticks | Saved vs N1 | Linked bytes added |
|:--|--:|--:|--:|
| `shared` = assigned answer | 160,596 | 474 | −4 |
| `open` | 159,884 | 1,186 | 390 |
| `merged` (operator) | 160,075 | 995 | 44 |
| **`compact`** (follow-up) | **159,991** | **1,079** | **38** |
| `alloc-shared` (both controls) | 158,367 | 2,703 | 146 |
| **`joint-compact`** (`repair` + `compact`) | **157,041** | **4,029** | **174** |

The open author chose the edge specified in the assigned request. The
region and traffic table made that edge salient. `open` went further by
keeping the decoded move live. Simply pasting it after L1 would use a
destroyed pointer. Given that conflict and a 100-byte limit, `compact`
retained 1,079 of 1,186 ticks. Its return-address trick was also found
by the operator. See [implementation and credit](ledger.md#l2-choosing-a-region-and-joining-two-answers).

The final panel improved **2.566% over N1** and **0.844% over the two
controls together**. Of 4,029 ticks removed, 2,703 were already available
to those controls. The second change added 1,073 ticks of savings after
the first, versus 1,079 alone. Installed H64 resource growth was 162
bytes; linked instructions and data grew by 174. The only source delta
is in `mac/m68k_hot.S`.

## What to retain in a larger optimizer

1. **Price the whole caller before asking for code.** There were 1.46M
   calls into attack on the panel. Moving arguments and saving registers
   cost more than the optimistic bound for eliminating duplicate move
   decoding. Conversely, a new rollback wrapper charges every accepted
   move, including ones that didn't benefit. [Traffic](evidence/traffic.json).
2. **Expose exit-specific facts.** The scanner may consume the list
   pointer. A successful search needs it back for the other king. A
   rejection can use a different saved frame. The chosen rollback
   tail keeps its return address in a register by deriving the only
   remaining board-relative address from another live pointer.
3. **Check composed calls.** Trying to capture an already-attacked king
   on a loaded board can leave zero nonpawns or a knight first. Both
   first-round specialists were wrong there. A separate shortcut passed
   per-move checks but failed when the next move inherited the previous
   check classification. [Minimal two-move case](cascade.py).
4. **Retain alternatives under a byte limit.** The fastest standalone
   rollback and geometry table lost the combined decision. A compact
   implementation with compatible inputs mattered more than another
   allocation of the largest version.

For the next pilot, sample **unrelated** regions. Freeze the profile
and operator solutions first. Give assigned and open authors equal
request and port budgets. Let one choose among the same priced regions
the other is assigned. Compare against the best applicable deterministic
and operator controls and charge failures, rediscoveries and design time.
Drop the claim that open selection helps if it cannot beat assigned
selection by the same whole-player gate at equal budget.

## Correctness and reproduction

[Interpreter harness](guest_lasso.py) · [state comparator](compare.c)
· [register sentinels](abi.S) · [private scanner test](scan_lasso.py).
The no-book diagnostic links a second, renamed N1 implementation.
Both copies are checked against their production code, normalizing
relocated absolute addresses but checking the targets. The comparator
checks both make entries, integer returns, complete Undo and Board
bytes, stale tails, history, lazy accumulator slots and nested rollback.
It normalizes only the two live accumulator addresses after checking
that each points at the right slot. The extra ABI pass dirties nine
registers and checks all eleven nonvolatile registers at each return.

The initial 5,100 comparisons and 513 added regressions include illegal
self-undo, check, pins, promotion, EP, castling, adjacency and discovered
attacks. Each of the eight extractable builds also passed 10,041 paired
ABI comparisons and both versions of the two-ply regression.
An additional test calls the private H64 scanner with both
selector encodings on 49,152 single-piece cases, 2,176 list prefixes
of length 0–16 and 10,304 blocked/resumed scans. It compares the public
reference, return flags and restored D2. [Counts](evidence/scan.json).
The [170-byte scanner](evidence/scanner.json), including its 16-byte
table, matched the linked scanner at both widths, alone and after L2.
See the [ledger](ledger.md) for failures that these tests alone miss.

All eight matched their reference's 299 JIT and 51 interpreter
submissions. They passed the 11 host perft tests and three guest perfts,
installed weight/decoder and history-table checks, memory and startup
tests. Each retained the 2 MiB TT and 256 KiB evaluation cache.

| Joint player | Resource bytes (growth) | Diagnostic bytes | Disk free | Free heap | Minimum free stack | Boot ticks JIT / interpreter |
|:--|--:|--:|--:|--:|--:|--:|
| H64 | 154,809 (+162) | 155,021 | 2,048 | 166,468 | 34,184 | 1,560 / 1,560 |
| H112 | 156,701 (+194) | 156,810 | 0 | 217,444 | 33,552 | 2,160 / 2,160 |

**The H112 disk has no free blocks.** The installed resource has 483
bytes left in its last allocation up to the 157,184-byte limit; the
diagnostic has 374. Reprice both actual builds for any further changes.
`repair` alone leaves one 512-byte disk block free at H112.

### Source extraction

All eight builds reproduced byte for byte from the sealed patches.
Both joint trees also extracted with Python's site packages disabled.
Use the repository root, Git, Python 3.12+, the pinned Git revision and
the [N1 prerequisites](../next/README.md#reproduction). Use fresh paths.

```bash
python3 -B heracles/soft/lasso/restore_lasso.py W64_s2-unroll joint-compact heracles/build/lasso-h64
python3 -B heracles/soft/lasso/restore_lasso.py W112_s2-loop joint-compact heracles/build/lasso-h112
```

`alloc` and `repair` select the deterministic control or the first
change only. `alloc-shared` selects both controls together.
Each patch applies to **N1 `p1-joined`**, including the
combined delta. [H64](evidence/W64_s2-unroll-joint-compact.patch)
· [H112](evidence/W112_s2-loop-joint-compact.patch). The two N1 files
have different line numbers above the edit. The transfer check compares
all hunk bytes except the line numbers, including context and counts.

| Verified disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-joint-compact.dsk` | `fdf43d5a4aa9524ff57e089f2511d42ef0c18d7e63f4479b0b158fa8f6d95585` |
| `W112_s2-loop-joint-compact.dsk` | `0147c32c70c98d8c13862f46ab9117a7e4519bfa5bf663157631d2c201522a0d` |

### Research machine

```bash
lasso() {
  powerprofilesctl launch -p power-saver -r lasso -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/lasso/$1" "${@:2}"
}
lasso archive.py
lasso archive.py rebuild
```

Replay checks the evidence, reconstructs the requests without calling a
model, repeats the allocation, geometry and selection calculations,
regenerates every proposal including rejected M and F, and verifies
the source trees and reports.
Rebuild uses the archived patches, restores five HFS timestamps and
checks the UCI executable, Mac application, linked code and every byte
of each 819,200-byte disk. The [experiment helper](pilot.py) operates
under `heracles/build/soft/lasso/`, with verified disks in `restored/`.
The power-saver jobs share one logical CPU, each capped at 60%, and
suspend at 80°C or sensor loss. Peak observed during qualification:
75.5°C.

For new measurements use empty scratch space. After restoring N1, the
measurements are independent of any new generation. `ask.py show KEY`
and `region.py show KEY` print a packet (`send` makes a new request).
To recreate a follow-up packet, first copy the parent response JSON
from `evidence/requests/` into `heracles/build/soft/lasso/requests/`.
The sender refuses to overwrite existing requests.

```bash
lasso pilot.py
lasso traffic.py
lasso allocate.py
lasso guest_lasso.py 64 reg R alloc safeM M-opt safeF repair cold cold-opt directed both packed
lasso decide.py select
lasso guest_lasso.py 64 shared open merged compact
lasso cascade.py 64 cold-opt repair
lasso combine.py
lasso guest_lasso.py 64 alloc-shared
lasso scan_lasso.py
for w in 64 112; do
  lasso decide.py "$w" alloc
  lasso decide.py "$w" pair
  lasso abi_lasso.py "$w" alloc alloc-shared
  lasso cascade.py "$w" alloc alloc-shared
  lasso verify_lasso.py "$w"
done
```

The original run also measured the later-rejected F and `cold-opt`
prototypes and ran `witness.py M F`. `archive.py freeze` was for
one-time capture of that history; it refuses to overwrite the record.
