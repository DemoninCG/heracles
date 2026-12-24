# Heracles 3.4 · direct self-play against released 3.3

Decision fixed 2026-12-20 NZDT, before any games in this comparison.

## Engine lock

Use **`W112_s2-loop-p1-joined`**, the [qualified N1 build](../../../../soft/next/evidence/W112_s2-loop-p1-joined.json).
It combines the [W3 seed 2 model](../../w2/extension.md), the I1 search,
S3, [P1 rematching](../../architecture/wide_pairs/results.md), and
[N1's update/readout and tactical changes](../../../../soft/next/README.md#measured-player-results).
No selection from these games. Keep the book, all quantized levels,
2 MiB TT, 256 KiB evaluation cache and 48 KiB extra stack.

Build from the archived sources, changing the displayed version to
3.4. Restore N1's five HFS dates. Require the **only** difference on
the 819,200-byte disk to be `HERACLES 3.3` → `HERACLES 3.4`, and
the C search probe to be byte-identical. Freeze the source delta,
build flags, two disk identities and opening hashes before play.

| Image | SHA-256 |
|:--|:--|
| N1 control | `847a4cd6bc9918d1644b57fac33d259bca199b9727d5ca62e22b9c0acabe6395` |
| Heracles 3.4, predicted from that one byte | `febb4aee87419382bfeeb50a42775c86081f5e52400714f4d55ae7906c4b5c2e` |
| Released 3.3, original R3 opponent | `1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe` |

## Match

* Use the [R3 referee and instrumentation](../README.md#r3--cyclic-402-on-max-plus)
  on Max Plus (7.8336 MHz MC68000, 4 MiB, System 6). Boot both
  disks fresh each leg. Play cyclic 40 moves in two hours, with
  eight free opening moves per side counting toward the first period.
  No book, pondering, tablebases, fixed node limit or score adjudication.
  Take claimable draws and score the 400-additional-ply cap as a draw.
* **1,200 reversed pairs, 2,400 games**. Use two unused blocks of the
  public `8moves_v3` Mac pool: zero-based `[28768,29368)` and
  `[32024,32624)`. Verify distinct starts under the campaign's
  symmetry key and exclude overlap with the preceding studies.
  Combine both blocks as one fixed test, with no early stopping,
  exclusions by outcome or interim changes to either player.
* Report 3.4's W/D/L, color scores, pair histogram, score and self-play
  Elo. Use the 1,200 opening-pair score means for the standard error
  (sample SD divided by √1,200), then transform the mean and 95%
  endpoints to Elo. Also report a two-sided paired sign-flip check,
  both extreme treatments of capped games, endings and clock usage.
* Require a positive paired lower 95% endpoint, no flags or illegal
  moves and exact replay for a confirmed equal-time gain. Reconstruct
  every result and debit from the turn log. Replay both sides' actual
  stops in their own C engines and check move, score, completed depth
  and count. This is a direct comparison of these two disks.
