# P22 machine log

## Boundaries and checks

Start at the [sealed discovery report](report.json), with P19 `search`
as the parent. Keep both real quiet-list score loads, the middle
bucket's zero, all rejected paths and the `m != MV_NONE` yield rule.
Only `flags` and `joint` replace the three consumer expressions.
Only `payload` and `joint` omit the score initialization. All changes
are confined to the computed-dispatch version of `engine/search.c`.
The [machine plan](machine.md) specifies the controls and decision rule.

* Re-solve the m68k unity AST and require the discovery result.
  Compare the portable expansion byte for byte. Instrument the P6
  native dispatcher on the parent and each variant. The parent must
  produce the original 15-field chronological hashes. Compare the
  other 12 fields in order, plus a stream keyed by event number
  containing each actual consumer, flag and selected history value
  (including the fallback). The observer never reads a missing flag
  or an uninitialized score. All H64 variants matched 3,358,369
  handler entries, 1,835,940 exits, 435,884 consumer events and all
  16 submissions. [Native records](evidence/W64_s2-unroll-native.json).
* Splice the candidate declarations, handlers and tests into a
  separate [guest challenge](guest22.c). Exercise 12 case families
  × 0–4 rejected duplicates × three score buckets × two buffer
  endpoints: **360 cases** per build. Include deferred captures
  after exhausting the quiet list, tactical underpromotions with and
  without capture, skipped quiets, empty results and a direct fallback.
  Require the specified exact yield sequence. Repeat all **28,260**
  P3 entry tests on each interpreter disk. The challenge uses a
  private no-book build and never supplies a time.
* Independently encode all four picker sites under the actual compiler
  assignments. Recheck the P19 generator, the P13a maker, rollback,
  exchange, evaluator and unchanged Q signatures. Resolve the new AB
  relocations. For each private call, solve backwards register demand
  across the caller and cross-check every whole-register exemption with
  the P12 forward search. Keep all original saves.

The first H64 comparison stopped **before timing** on a mismatch
between production and the no-book test. The complete canonical AB
images agreed. A side log compared the absolute addresses of two relocated tail
jumps (`q_entry`, `eval_position`) and the offset of a root unmake call
in the no-book search (2,776 vs 2,794). Compare those two verified
symbolic jump targets; for the book-dependent root site compare the
edge and recomputed demand. Retain both raw reports. Keep all AB/Q
site offsets, resolved references, code and demands exact. No
candidate or guest test changed.

## H64 screen

Protocol `15675a92ba90f1c2072ad7411c78e8f17aaa5e9175bcdf61e9c40f0fb3f1f4bc`.
All three interpreter builds passed. AB size below is the linked
entry length, measured on the test disk when HFS refused production.
The last two columns are actual installed resource bytes.

| Program | AB bytes | Frame | Ordinary | Late | Second | Panel | Production | Diagnostic |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| [P19](../stencil/evidence/W64_s2-unroll-search-panel.json) | 10,040 | 484 | 40,434 | 59,774 | 42,464 | 142,672 | 156,896 | 157,108 |
| [flags](evidence/W64_s2-unroll-flags-panel.json) | 10,034 | 484 | 40,296 | 59,513 | 42,330 | **142,139** | 156,899 | 157,111 |
| [payload](evidence/W64_s2-unroll-payload-panel.json) | 10,382 | 488 | — | — | — | — | volume full | — |
| [joint](evidence/W64_s2-unroll-joint-panel.json) | 10,280 | 484 | 40,476 | 59,724 | 42,445 | 142,645 | 157,124 | volume full |

* `flags` saved 138 / 261 / 134, **533** total vs 286 required.
  It kept the score initialization. The gain exceeds the gross
  356.124 ticks of one set of stack clears. The timing alone cannot
  identify what fraction came from those clears.
* `payload` reached `Heracles_APPL` but failed `hcopy` on the standard
  production volume. There is no compatible stock price. `joint` fit
  production with 60 resource bytes left but failed diagnostic
  `hcopy`. Its production panel saved just 27 and **lost 42** on
  ordinary. Relative to `flags`, removing one more initializer cost
  **506 ticks and 225 installed bytes**. The diagnostic compile also
  warned that `m_hist` might be uninitialized at the pruning test.
  The proof depends on guarded demand; GCC need not infer that fact
  or produce better code without the definition.
* The [P19 caller](evidence/W64_s2-unroll-parent-links.json) has a
  conservative post-call mask `134189055` on AB make and unmake.
  This excludes D6. On **all three** new no-book images the new mask
  is `134217727`, all tracked parts. Both available production images
  agree. This is a lost static exemption, not evidence that any
  particular path reads D6. The AB inline selection assignments
  themselves agree across the three variants.
* [Freeze](evidence/choice.json) just `flags`. No reduction of the book,
  change of startup or extra variant to rescue a failed installation.

## Qualification

[H64 `flags`](evidence/W64_s2-unroll-flags-decision.json) saved
1,632 / 3,209 / 2,028 full ticks, **6,869** total against 4,324
required. Throughput +0.31879% over P19. The `speed_pct` field
in the raw record, +7.92181%, is relative to P2a. Both stock cores
booted in 1,680 ticks. The diagnostic left 73 resource bytes, the
guest reported 164,378 free heap bytes, and the minimum untouched
stack was 34,316 bytes. Only this source hunk could transfer.

[H112 `flags`](evidence/W112_s2-loop-flags-panel.json) matched the
normalized H64 hunk `ebf9b01e…`, all 16 submissions and the
[native stream](evidence/W112_s2-loop-native.json): 3,253,901 entries,
1,743,098 exits and 437,847 consumer events. The no-book disk passed
the same 28,260 entry and 360 picker cases. The linked AB entry was
10,028 bytes. Against the [H112 parent](../stencil/evidence/W112_s2-loop-search-panel.json):

| Stock H112 | Ordinary | Late | Second | Total | Saved | Required |
|:--|--:|--:|--:|--:|--:|--:|
| Panel | 46,546 | 67,580 | 49,635 | 163,761 | 480 | 329 |
| [Full](evidence/W112_s2-loop-flags-decision.json) | 739,461 | 973,564 | 796,588 | 2,509,613 | 6,811 | 5,033 |

Saved 139 / 218 / 123 on panel and 1,632 / 3,146 / 2,033 on full.
Throughput +0.27140% over P19, +7.82798% over P2a. Production /
diagnostic resources 155,829 / 155,970 bytes, free heap 218,456,
minimum untouched stack 33,720, startup 2,160 ticks on both cores.
Installed size rose by three bytes for both builds at both widths.
No incremental `joint` control advanced. The H64 / H112 full
qualifications took 138.4 / 159.5 wall seconds under the shared
guard; the stock campaign peaked at 54.5°C.

## Archive and independent rebuilds

The [21 records](evidence/hashes.json) include raw linked evidence
from both P19 parents and every candidate, both failed installations,
the pre-transfer decision and the two full results. Manifest SHA-256
`a797215c2bc054da97058c81e6f89bc9ed75c798c040192a952be635ba85c99e`.
The [selection](evidence/selection.json) contains only `flags` at
each width. The discovery inputs and their separate seal are unchanged.

[Offline replay](seal22.py) reproduced both target analyses, native
comparisons, source changes, capacity decisions and stock comparisons.
Clang warned about the ignored GCC `optimize` attributes on H112;
it supplies the AST, not the measured code. Separate `python3 -SB`
extractions and Retro68 builds matched the host executable, application,
linked proofs and all 819,200 disk bytes after restoring five HFS dates.
Archive peak 55.6°C; replay and rebuilds each peaked at 56.0°C.
