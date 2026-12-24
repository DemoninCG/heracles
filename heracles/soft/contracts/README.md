# P3 · Can a model change the contract without a manual port?

**Yes for implementation; no measured advantage for invention here.**
Two decisions at search entry together raised fixed-work throughput
**0.843% at H64 and 0.714% at H112** over [P2a `local`](../paths/README.md).
Neither model proposal beat the deterministic contract changes by
the required margin. The comparison cost four requests, including two
transport failures. No proposal required editing.

[Protocol](plan.md) · [locked inputs](evidence/protocol.json) ·
[log](ledger.md) · [selection](evidence/selection.json) ·
[manifest](evidence/hashes.json)

## What the proposer got to change

The operator chose the cuts, typed language, verifier, lowerer and
controls. Each arm got two attempts per cut, with the same ceilings:
180 wall seconds for proposal, then 180 for checking and measuring,
including at most 5 per proof query. **A** reorders operations in
the original contract. **B** changes the contract deterministically.
**C** gets a stateless model reply, then another with feedback on the
first. All use [the same backend](lower.py). Text is parsed as data.
The [protocol hash](evidence/hashes.json) fixed 12 files, the controls
and their prices before C. No replacement requests.

* **R: repetition or fifty moves.** Of 1,013,117 calls, 375,273
  nonempty scans visited 3,933,272 slots. Just 7,176 high words
  matched, of which 7,144 were repetitions. A single-plane negative
  answer can settle the matter; any positive needs the original
  check. Generate a `CMP`, pointer step preserving condition codes,
  and `DBEQ` loop. Exact scans instead have to update *both* pointers.
  [The proof](language.py) asks if **any** recorded index could be
  missed or any access out of bounds, including underflow, even/odd
  ply, FEN halfmove clocks greater than recorded history and ply
  beyond storage. Exact scans must also exclude all spurious indices.
* **W: mate-distance window.** Just 254 of 998,722 windows needed
  clamping. WB2 recognizes a null window `b = a + 1` with
  `unsigned16(a + 28937) < 57873`. The latter puts `a` in
  `[−28937, 28935]`, so both endpoints survive even at ply 63 and
  the addition cannot wrap. Otherwise run the ordinary clamp.
  Check the returned lower bound, cutoff decision, and both bounds
  if play continues, for **all** 16-bit endpoints, even crossed ones.

The SMT proofs cover the decision language. Check emitted code
separately: [independent rejection witnesses](evidence/faults.json)
for nine incorrect trees, [interpreter cases](probe.c) on a no-book
disk (13,860 R or 14,400 W per build), and [linked comparisons](link.py)
between production and diagnostic search code, resolving book-dependent
addresses and checking PC-relative calls. These are different checks;
the SMT result alone would not catch a bad register constraint.

## Discovery on H64

| Arm, attempt | R panel ticks | W panel ticks |
|:--|--:|--:|
| Parent | 154,313 | 154,313 |
| A1 | 153,965 | 154,313 |
| A2 | 153,776 | 154,313 |
| B1 | 152,803 | 153,807 |
| B2 | 153,036 | **153,536** |
| C1 | [transport](evidence/RC1.json) | [transport](evidence/WC1.json) |
| C2 | [**152,777**](evidence/RC2.json) | [153,807, same tree as B1](evidence/WC2.json) |

RC2 avoids computing `min(ply, halfmove)` by falling back when
`halfmove > ply`. That sends 5,034 extra calls straight to the old
routine. For every input on which both RC2 and RB1 filter, their
indices and comparisons are identical. RC2 won 26 panel ticks
overall but lost 15 on the second subset and used 39 more bytes.
**Do not infer superiority** from the winning rank. The full result
reverses it at both widths.

Each first request failed with `ModelNotFoundError` in 0.63 s. RC2
used 8.20 s plus 46.37 s for checks and price. WC2 used 16.52 s plus
69.44 s charged, including the cached measurement. Control charges
were 65.82–75.87 s each, including the original interrupted checks.
The API supplied no token or dollar totals. No second attempt saw a
semantic counterexample, so this sample cannot test that feedback loop.

## Full suites

Freeze the best eligible controls and the qualifying C leader by
panel ticks, resource bytes, then attempt ID. Require ≥0.2% fewer
aggregate ticks and strict improvement on all three subsets on both
panel and full. Require the joint build to beat **each** leader too.

| Player | H64 ticks | H112 ticks | H64 / H112 throughput vs parent |
|:--|--:|--:|--:|
| P2a `local` | 2,325,430 | 2,706,065 | — |
| RA2 | 2,321,925 | diagnostic didn't fit | +0.151% / — |
| RB1 | 2,311,867 | 2,692,929 | +0.587% / +0.488% |
| RC2 | 2,312,527 | 2,693,387 | +0.558% / +0.471% |
| WB2 | 2,312,917 | 2,693,635 | +0.541% / +0.461% |
| RC2 + WB2 | [2,305,996](evidence/W64_s2-unroll-joint.json) | [2,686,875](evidence/W112_s2-loop-joint.json) | **+0.843% / +0.714%** |

RA2 missed the full H64 cutoff. Its 157,044-byte H112 production
resource fit, but the diagnostic installation exhausted the volume.
The joint panels took 152,348 and 175,423 ticks. Incremental full
throughput over RC2: +0.283% and +0.242%. Adding isolated savings
would overpredict by about 6,000 ticks at either width. These are
**whole-player** decisions, with unchanged submissions and 20,464,839 /
20,465,055 timed nodes. The joint resources cost 154,826 / 156,685
bytes, the memory builds 155,038 / 156,826. Both retained 2 MiB TT,
256 KiB evaluation cache and the original accelerators. Throughput
over original W2 is +7.962% / +7.804%. No games were played here.

## Reproduce

With the earlier source records and Git, extract to a fresh directory:

```bash
python3 -SB heracles/soft/contracts/restore_contracts.py W112_s2-loop joint /tmp/opencode/p3-wide
```

Also supports `W64_s2-unroll` and independent `RC2`, `RB1`, `WB2`
builds. All eight restored UCI executables, applications and tournament
disks matched byte for byte. On the research host, install `z3-solver==4.13.4.0` in
`heracles/build/soft/contracts/deps`. Run the offline audit below;
append `rebuild` for new independent disk builds. No model connection
or new proposal is needed.

```bash
powerprofilesctl launch -p power-saver -r P3 -- nice -n 15 \
  /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
  heracles/soft/contracts/audit_contracts.py
```
