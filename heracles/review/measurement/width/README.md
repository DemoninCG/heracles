# W1 · width and weight precision at fixed nodes

Round-table entry 10's proposal 1, pre-registered in [plan.md](plan.md)
before any W1 net was trained or any W1 game was played. Owner's purpose:
decide where the superoptimization work goes (network capacity or the 3.4
search features), and whether a compression plan belongs in FUTURE_IDEAS.

## Status

**Follow-up:** [W2](../w2/README.md) fit H64, H80 and H96 at the full
shipped precision. H64 beat the frozen 3.4 candidate on Max Plus.
H96 won the fixed-count selection; the H96 vs H64 tournament match
was inconclusive. [W3](../w2/extension.md#h112-vs-h64--cyclic-402)
then established H112 as the tournament benchmark, **+23.3 [+13.1, +33.6]**
over H64. The W1 verdicts below describe the earlier host study.

| Step | State |
|---|---|
| G0: source snapshot rebuilds the F2/C binary `d2a93a8a…` | passed |
| Tools: trainer patch, builds (G1/G2), game driver (G3/G4) | passed smoke tests |
| Training: 8 nets, 04:02–07:07 NZDT (shared CPU), peak 76.1 °C | done |
| G1/G2 on all ten engines | passed after incident 1 (plan.md): lane bound replaced by the rigorous per-square bound; W64_s1's worst-case score bound accepted by rule |
| G4: every arm and seed pairing at 1,024 counts | passed (64 games, legal moves) |
| S16 screen: 16,000 pairs, 07:13–08:07 NZDT, peak 75.0 °C | done: W64 and N40 advance |
| C98 confirmation: W64 and N40, 8,000 pairs, 08:08–10:59 NZDT, peak 76.8 °C | done: **W64 pays**, N40 does not; no extension needed |
| Reported | round-table entry 12; three rows in `docs/TRIED_IDEAS.md` (network size and quantization table) |

**Training diagnostics** (validation MSE on the shared 5% split; not decisions):

| Arm | Float | Quantized as shipped | Network bytes |
|---|---:|---:|---:|
| C48 (BIG20_s1/s2) | .004032 / .004047 | .004098 / .004109 (8-bit LUT) | 32,532 / 32,470 |
| N40 | .004210 / .004180 | .004289 / .004256 | 26,985 / 27,103 |
| W64 | .003844 / .003821 | .003913 / .003880 | 42,803 / 42,997 |
| W64q | .004316 / .004238 | .004536 / .004445 (codebook) | 25,226 / 25,435 |
| W80q | .004138 / .004122 | .004285 / .004272 (codebook) | 31,643 / 31,811 |

## Files

| File | Role |
|---|---|
| [plan.md](plan.md) | Pre-registration: arms, games, prices, decision rules |
| [trainer-codebook.patch](trainer-codebook.patch) | `--codebook K`: k-means levels fitted when QAT starts, nearest-level QAT, `SAVE.cb` |
| [train.sh](train.sh) | The eight trainings, BIG20 recipe and split |
| [w1build.py](w1build.py) | G0; export (optional codebook), G1 checks, head files, host binary, G2 |
| [w1design.py](w1design.py) | Stage designs from build manifests |
| [w1games.py](w1games.py) | Arm-versus-control games (G3 determinism, legal moves) and the analysis |
| [g1_audit.py](g1_audit.py) | Incident 1: both lane bounds, score bounds and real-position extremes for all ten nets |
| [lossless.py](lossless.py) | Follow-up probe: context entropies of the stored input-layer indices (`logs/lossless.json`) |
| `designs/`, `logs/` | Stage designs, ledgers and guard logs |

Outside git, in `/home/corban/heracles-tune-data/width/`:
* `src/f2`: `tune/x01` 5eca709 plus `method/switchboard-f2.patch`.
* `trainer/`: the patched trainer and its source.
* `nets/`: models, logs and codebooks.
* `engines/NAME`: per-net sources, `nnue_data.h`, heads, binary and manifest.

## Replay

From the repository root, with `py=/home/corban/chessmaster/.venv/bin/python`:

```sh
W=heracles/review/measurement/width
G="$py -B heracles/review/measurement/throughput/mguard.py 1200"
powerprofilesctl launch -p power-saver -r "W1" -- $G $W/logs/train-guard.tsv bash $W/train.sh
for n in C48_s1:BIG20_s1 C48_s2:BIG20_s2; do
  $py -B $W/w1build.py build ${n%%:*} /home/corban/heracles-tune-data/nets/${n##*:}.bin
done
for a in N40 W64 W64q W80q; do for s in 1 2; do
  cb=/home/corban/heracles-tune-data/width/nets/${a}_s$s.bin.cb; [ -e $cb ] || cb=
  $py -B $W/w1build.py build ${a}_s$s /home/corban/heracles-tune-data/width/nets/${a}_s$s.bin $cb
done; done
$py -B $W/w1design.py screen $W/designs/S16.json
powerprofilesctl launch -p power-saver -r "W1" -- $G $W/logs/S16-guard.tsv \
  $py -B $W/w1games.py run $W/designs/S16.json $W/logs/S16.jsonl
$py -B $W/w1games.py analyze $W/designs/S16.json $W/logs/S16.jsonl $W/S16-result.json
```

C98 follows the screen's `advance` list (`w1design.py confirm OUT ARM [ARM]`).

## Results

### S16 · the screen at 16,384 counts ([`S16-result.json`](S16-result.json), ledger `logs/S16.jsonl`)

32,000 games. Draws 29.4%, mean 107.6 plies. Endings: 12,745 resignations,
10,806 tablebase, 4,190 draw claims, 2,912 mates, 1,286 adjudicated draws, 34
draw rules, 27 caps. Elo is against C48; all arms run ALPHARED1, CORR, CONTH
and SE.

| Arm | Price | **E16 pooled [95%]** | raw | k90t8 | 0.8·E16 | Advances |
|---|---:|---:|---:|---:|---:|---|
| N40 | −6.1 | −12.3 [−18.7, −5.9] | −11.3 | −13.2 | −9.8 | yes (0.8·(E+1.96SE) = −4.7 > −6.1) |
| **W64** | +12.2 | **+39.3 [+33.1, +45.6]** | +40.8 | +37.9 | +31.4 | **yes, first** |
| W64q | +12.2 | −51.9 [−58.4, −45.4] | −44.6 | −59.2 | −41.5 | no |
| W80q | +24.3 | −13.1 [−19.6, −6.7] | −8.2 | −18.1 | −10.5 | no |

* **By seed pairing.** W64 scored +30.1, +48.1, +39.6 and +39.4 (arm seed ×
  control seed). Every interval excludes zero, including W64_s1's, the net
  accepted under incident 1.
* **Precision penalty Δq = E(W64q) − E(W64): −91.2 [−99.9, −82.4]**, paired
  over 2,000 lines. By plan.md decision 3: **not viable**.
* **Why the codebook failed (inference).** The fitted levels (W64q_s1:
  …, −20, −11, −3, 5, 12, 21, …) are 8–10 units apart where most weights
  lie, against a step of 1 in the shipped codebook's [−96, 96]. That is
  coarse exactly where the network's knowledge is. Validation loss agreed:
  +15% for the codebook against −5% for the width.
* **Loss against games, for knowledge changes (inference).** Within this
  recipe, validation loss ranked all five arms the same way the games did.
  That contrasts with calibration, where entry 10 found labels and games
  disagree in sign.

### C98 · the confirmation at 98,304 counts ([`C98-result.json`](C98-result.json), ledger `logs/C98.jsonl`)

16,000 games under k90t8 on lines [12000, 16000). Draws 43.2%, mean 113.2
plies.

| Arm | Price | **E98 [95%]** | Pentanomial | E98 − price | **Verdict** (plan.md decision 2) |
|---|---:|---:|---|---:|---|
| **W64** | +12.2 | **+44.4 [+38.7, +50.0]** | 178 / 751 / 1404 / 1211 / 456 | **+32.2** | **pays** (lower bound > price) |
| N40 | −6.1 | −18.0 [−23.6, −12.4] | 350 / 1092 / 1451 / 836 / 271 | −11.9 | **does not pay** (upper bound < price) |

* **By seed pairing.**
  * W64: +49.3, +48.3, +36.3, +43.7, every interval above +25.
  * N40: −14.6, −23.7, −26.8, −7.0.
* **Depth.** Both effects grew from 16k to 98k under the same calibration:
  * W64: +37.9 → +44.4;
  * N40: −13.2 → −18.0.

  F1/F2's 0.8 shrinkage of evaluation effects did not apply to capacity
  here. The screen's rule was therefore conservative.
* **Price sensitivity.**
  * Measured against the 3.4 engine, whose features make the network's share
    of time about 19% smaller, the price would be about 9.9 Elo.
  * If a first Mac port of H64 uses the generic readout, losing D32's ~2.2%,
    the price rises to about 16.6 Elo.

  Either way the net value stays far above zero (about +28 to +35).

### Verdicts (plan.md decisions 1–3)

1. **Width pays.** H64 at the shipped precision is worth about +44 Elo at
   fixed nodes at the target depth, with CORR, CONTH, SE and ALPHARED1 on,
   against a modelled time price of about 12. H40 loses more than its time
   refund.
2. **Five-bit compression, as specified, is not viable.** A 32-level k-means
   codebook with 10 epochs of QAT costs −91 Elo at H64. H80 at five bits
   (−13.1 at 16k) is worse than H48.
3. **What follows** (plan.md decision 4; inference):
   * Port H64 to the Mac. That needs a readout for 32 pairs per view
     (generic first, then D31/D32-style programs), the D28 bank generalised
     to H64, and a RAM plan: about +290 KB, against 167 KB free in the full
     3.4 build.
   * Measure guest ticks, then confirm on Max Plus at cyclic 40/2 against the
     3.4 base.
   * Evaluator capacity is now a priced, large lever, and plain width is the
     bar any invented primitive must beat.
   * Widths above 64 are untested at the shipped precision. At 622 bytes per
     neuron, H72 does not fit today's free bytes.
