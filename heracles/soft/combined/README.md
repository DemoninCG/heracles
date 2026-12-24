# P20 + P21 · Heracles 3.5 integration reference

**Use `W112_s2-loop` from [restore_combined.py](restore_combined.py)**
for the H112 player and `W64_s2-unroll` for the H64 comparison.
These are complete trees, including the earlier optimizations. The two
patches in this directory are alternatives by width, each relative to
[P19 `search`](../stencil/README.md). The extractor checks each parent
archive, the source inventory and the final diff.

**From the engine locked for 3.4:** H112 took 2,494,018 instead of
2,798,430 ticks on the same 20,465,055 counts, **+12.206% throughput**
or **10.878% less time**. The larger +16.140% comparison starts at
W2, before the optimizations already in 3.4. [P22 `flags`](../yields/README.md)
was measured on P19 separately and is absent from this reference.

[Plan](plan.md) · [protocol](evidence/protocol.json) · [decisions](evidence/selection.json)
· [H64](evidence/W64_s2-unroll.json) · [H112](evidence/W112_s2-loop.json)
· [manifest](evidence/hashes.json)

## Reproduce

From the repository root, with Git, Python 3.12+, revision `ff127dd8`
and the research evidence (`heracles/soft/` and the `v34`, `w2` and
`architecture/wide_pairs` archives under `heracles/review/measurement/`):

```bash
python3 -SB heracles/soft/combined/restore_combined.py W112_s2-loop heracles/build/soft/combined/new112
python3 -SB heracles/soft/combined/restore_combined.py W64_s2-unroll heracles/build/soft/combined/new64
```

Use fresh destinations. Each contains `heracles/engine` and
`heracles/mac`. Both use `HERACLES_CFLAGS='-DHERACLES_V33 -DC3=3 -DQ_MARGIN=32'`.
Keep the width-specific trained headers, H112 lean startup, the layout
and assembly together. The dated flag name selects the tested network
interface. These are research builds with the incumbent quiescence rule.
For a release port, compare the restored tree to the target branch,
including startup, resource and build files. Recheck the linked code,
capacity and whole-player traces after any integration edits.

**Porting from locked 3.4.** Compare the [3.4 source manifest](../../review/measurement/v34/final/evidence/engine.json)
with [H112 `sources`](evidence/W112_s2-loop.json). Of the 38 files in
3.4, 30 match exactly, including the trained `nnue_data_v33.h`, book
and history headers. The seven implementation files that differ are
`engine/{movegen.c,nnue.c,rice.h,search.c,tt.c}`, `mac/CMakeLists.txt`
and `mac/m68k_hot.S`. Include the two additional startup files listed
below. The eighth difference is `engine/version.h`: this research
tree still displays **3.3**. Keep release identity under the control
of the integration build. To compare two fresh trees, restore the
[3.4 reference](../../review/measurement/v34/final/README.md#restore-the-engine)
separately and diff before compiling.

**Source inventory vs the corresponding W2 tree.** Both widths differ
in `engine/{board.c,continuation.h,correction.h,movegen.c,nnue.c,nnue_data_v33.h,rice.h,search.c}`
and `mac/m68k_hot.S`. H112 also differs in `engine/tt.c` and
`mac/CMakeLists.txt`, and adds `mac/crt_inflate.c` and the **empty**
`mac/segs.txt`. The latter is required by the linker. Despite its name
the lean CRT file supplies exit stubs; this build uses uncompressed code.
The complete 38 / 40 file hashes are under `sources` in the two full
records. The W2 comparison is a way to check the scope of a port, not a
diff against a later release.

On the research machine with the [P2 prerequisites](../paths/README.md#reproduction):

```bash
run() {
  powerprofilesctl launch -p power-saver -r combined -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py "$@"
}
run heracles/soft/combined/seal_both.py
run heracles/soft/combined/seal_both.py rebuild
```

The first command audits the recorded measurements. The second extracts
each source independently under `python3 -SB`, compiles it and checks the
UCI, application, linked contracts and all 819,200 disk bytes after
restoring only the [five HFS dates](../../review/measurement/v34/package.py).
The output directory is `heracles/build/soft/combined/restored/`.

| Disk | SHA-256 |
|:--|:--|
| `W112_s2-loop-combined.dsk` | `e3e8fb042aa80400b449f1b5b50c532596ae69f19f4af9767614091f343affa6` |
| `W64_s2-unroll-combined.dsk` | `25426b74c3193f25d1fa8c014c7554b338153daa422fc3344103e306de61dba3` |

## Contracts to preserve when porting

* **Evaluator:** the [P1 lane order](../../review/measurement/architecture/wide_pairs/results.md),
  [N1 update/readout](../next/README.md) and [P4 mixed scales](../tiles/README.md)
  belong together. Verify the decoded logical tables, history pointer
  and lazy accumulator state. H64 uses the move-difference bank;
  H112 uses direct updates.
* **Search:** the [paired picker](../paths/README.md) expects corresponding
  score and move buffers exactly 32,768 bytes apart. Only the main
  tactical entry calls `n1_gen` in mode 2. Raw output arrays lack that
  paired-storage guarantee. Preserve public calls, legal and self-undone
  results, Board and Undo contents, node charges and polling points.
  Recompute [call-site demand](../preserve/README.md) if code changes.
* **Last two edits:** [P20](../streams/README.md) relies on real origins,
  padded sentinels and an unobserved, disjoint output stream. The
  [P21](../filters/README.md) two-loop dispatch must retain the general
  en-passant cases. Match move bytes **in order**, including promotions.
* **Acceptance:** for each width the full JSON gives `jit.suites` with
  the trace hashes and node counts, `bank`, `guest_tables`, `startup`,
  `runtime` and `memory`. Test the actual 3.5 installation, including
  independent diagnostic space and both cores. A changed application
  or book needs its own timing and disk evidence.

## Measured results

The join passed **against each parent** and their common P19 input.
Stock Max Plus, 4 MiB, System 6. The short panel is 4 / 6 / 6
searches. Full times cover 56 / 96 / 96. All three subsets improved
on both panel and full, with at least 0.2% fewer aggregate ticks.
The [H64](evidence/W64_s2-unroll-decision.json) and
[H112](evidence/W112_s2-loop-decision.json) decisions use the named
parents. `speed_pct` in each raw full record still uses P2a.

| Width | Panel | Ordinary | Late | Second | Full | Timed nodes |
|:--|--:|--:|--:|--:|--:|--:|
| 64 | 141,353 | 624,162 | 841,890 | 673,181 | **2,139,233** | 20,464,839 |
| 112 | 162,938 | 733,103 | 969,818 | 791,097 | **2,494,018** | 20,465,055 |

| Comparator | Panel ticks saved 64 / 112 | Full ticks saved 64 / 112 | Throughput gain 64 / 112 |
|:--|--:|--:|--:|
| P19 `search` | 1,319 / 1,303 | 22,372 / 22,406 | 1.04580% / 0.89839% |
| P20 `joint` | 392 / 403 | 8,512 / 8,435 | 0.39790% / 0.33821% |
| P21 `split` | 928 / 901 | 13,867 / 13,967 | 0.64822% / 0.56002% |
| P2a `local` | — | 186,197 / 212,047 | 8.70391% / 8.50222% |
| N1 `p1-joined` | — | 279,679 / 304,412 | 13.07380% / 12.20569% |
| W2 | — | 350,358 / 402,538 | **16.37774% / 16.14014%** |

Throughput is `100 × (old ticks / new ticks − 1)`. Both players matched
all six W2 trace hashes and counts within width, including the 51
additional searches. The 51 interpreter checks, 11 host perfts, three
guest perfts, 2 MiB TT and 256 KiB evaluation cache passed. This measures
fixed work. Earlier clock matches were played with different disks.

The N1 row compares the archived [H64](../next/evidence/W64_s2-unroll-p1-joined.json)
and [H112](../next/evidence/W112_s2-loop-p1-joined.json) runs. The
[3.4 lock](../../review/measurement/v34/final/README.md#what-is-frozen)
points to that H112 qualification. After HFS date normalization the
stamp changed only one disk byte. Both research endpoints have the
same host probe, ROM, emulator, flags, counts and six trace hashes
within each width. At 60 ticks/s the H112 rate rose from 438.8 to
492.3 counts/s and production shrank by 687 bytes.

| Width | Production / diagnostic bytes | Free HFS bytes | Free heap | Least untouched stack | Startup JIT / interpreter |
|:--|--:|--:|--:|--:|--:|
| 64 | 156,890 / 157,102 | 0 / 0 | 164,388 | 34,316 | 1,680 / 1,680 |
| 112 | 155,820 / 155,961 | 1,024 / 1,024 | 218,464 | 33,720 | 2,160 / 2,160 |

## Laboratory notes

The only changes to P19 are [P20](../streams/README.md) in `engine/movegen.c`
and [P21](../filters/README.md) in `mac/m68k_hot.S`. Both patch orders
produced the same complete inventory. Reuse of the separate no-book
challenges required matching the relocated quiet function and all its
generated instances, the independently encoded tactical function and
Q tail, and the inherited search, private ports and evaluator contracts.
The [H64](evidence/W64_s2-unroll-checked.json) and
[H112](evidence/W112_s2-loop-checked.json) records include those checks
and the installed table checks. The H64 result preceded unchanged H112
transfer. No new search or model proposal was involved.

For this one pair, adding the sibling prices and subtracting the common
parent missed each panel by one tick. Actual minus forecast on full:
**−7 / +4 ticks**. Both production sizes matched. H64 diagnostic size
exceeded the estimate by **32 bytes**, leaving 82 to the 157,184 ceiling.
Even with separate files and stable code, measure the final installation.
Stock runs took 186.0 / 200.0 s under the shared guard, peak 54.8°C.
Offline replay and both independent disk rebuilds passed.
Manifest `b9a9b252e1eb4225c0c5026f952f52e6c904537157d16029c616d6abc523b345`.
