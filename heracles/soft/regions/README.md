# P6 · Optimizing the point where search resumes

Changing the move picker's continuation from a small integer to a
label address increased fixed-work throughput **2.325% at H64** and
**1.983% at H112**. At H112 this required the matched lean startup.
The original production disk [did not fit](refusal.txt).

## Player results

| Input or change | Panel | Full ticks | Installed / diagnostic bytes | Heap / least untouched stack |
|:--|--:|--:|--:|--:|
| H64 P2a | 154,313 | 2,325,430 | 155,058 / 155,270 | — |
| [H64 thread](evidence/W64_s2-unroll-thread.json) | 150,351 | 2,272,600 | 155,404 / 155,616 | 165,874 / 34,184 |
| H112 P2a | 177,290 | 2,706,065 | 156,917 / 157,058 | — |
| [H112 lean](evidence/W112_s2-loop-lean.json) | 177,290 | 2,706,063 | 146,705 / 146,846 | 227,580 / 33,552 |
| [H112 lean-thread](evidence/W112_s2-loop-lean-thread.json) | 173,478 | 2,653,443 | 147,019 / 147,160 | 227,266 / 33,552 |

All three timed subsets improved at each width. 20,464,839 / 20,465,055
timed nodes; identical submissions, 51 additional interpreter searches,
guest perft, 2 MiB TT, 256 KiB evaluation cache. Startup 1,560 / 2,160
ticks. These measurements don't establish a change in tournament Elo.

## Where the time went

* [Instrument](observe.py) a private interpreter at instruction execution,
  after precharge and before decoding the next instruction. Find the
  running segment with three independent anchors. Match every reached
  word in the measured span to the linked ELF. The observer covers
  98.9–99.1% of tick clocks. Score players on the stock emulator.
* [Rank costs](economy.py) within functions. AB alone accounts for 31.1%
  on H64. The four-instruction dispatch sequence costs 0.704%. Scalar
  frame copies over register copies cost 3.33% across *all* slots. A
  separate [SEE shortcut](first.py) cannot simply ignore the moving
  piece: 1,409 first scans missed a defender when the origin stayed
  occupied.
* The operator chose the loop and mechanisms. [Lift](p6_resume.py)
  its states and successor sets, treating chess operations as opaque.
  Emit direct internal transfers, computed resume, narrow cursor
  components and combinations. Preserve per-move history on rejected
  duplicates and the **successor** observed by quiet pruning. Compare
  chronological [native streams](native.py), including 3,358,369
  stage entries and 1,835,940 exits at H64. Independent linked jump
  counts agreed on every subset at both widths.
* All [six H64 screens](ledger.md) qualified. The single `thread`
  mechanism won. Adding direct inner edges made it slower. Freeze the
  exact source hunk before H112; report [matched transfer](transfer.md)
  separately. The choice uses neither full-suite nor H112 prices.
* [Disjoint attribution](evidence/delta.json) found 484,765,008 fewer
  clocks and 32,654,324 fewer instructions inside H64 AB. Totals outside
  AB tied. Net dispatcher savings were 117,916,104 clocks. **248,946,352**
  came from scalar frame copies after the compiler reallocated the whole
  function. Local instruction removal badly underestimated this change.

**Timing sensitivity.** Two H112 PCs failed the observer's price sanity
check. The stock generated table gives a zero taken price to five even
short conditional branch opcodes: `6216 6286 62b0 6e20 6e92`. Both cores
use it. [Charging 10 instead](branch.py) in a private build changed no
rankings or gates among [14 panel disks](sensitivity.json). The reported
results retain the stock prices.

## Reproduce

[Plan](plan.md) · [ledger](ledger.md) · [manifest](evidence/hashes.json)
· [choice](evidence/choice.json) · [decision](evidence/selection.json).
Use the same P2 build inputs and P3 Python environment. All compute
here and in subsequent stages uses the guarded launcher from repo root:

```sh
run() {
    powerprofilesctl launch -p power-saver -r soft -- nice -n 15 \
        /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py "$@"
}
run heracles/soft/regions/seal_regions.py
run heracles/soft/regions/seal_regions.py rebuild
run heracles/soft/regions/restore_regions.py W64_s2-unroll thread heracles/build/soft/regions/new64
run heracles/soft/regions/restore_regions.py W112_s2-loop lean-thread heracles/build/soft/regions/new112
```

The first command checks the sealed profiles, generation, decisions and
parent contracts without rerunning the emulator. `rebuild` reproduces
both winning disks and H112 `lean`, restoring only the five HFS dates.
Source extraction also works under `python3 -SB` with Git. Use fresh
destination directories.
