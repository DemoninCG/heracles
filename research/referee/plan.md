# Plan, fixed before the first game (29 December 2026)

All arms use starts 0-255 of `starts.jsonl.gz`, both colors, against 3.6 Simple. Contrasts are paired by start and clustered by opening family. No arm is extended after its result is seen.

| Arm | Policy | Counts, against | Question |
|---|---|---|---|
| `teacher` | `ORD:T:2` | 16k v 16k | Does the ordering oracle repeat? |
| `own` | `ORD:N:2` | 16k v 16k | How much of it is one-ply search with the evaluation we already have? |
| `zero` | `ORD:Z:2` | 16k v 16k | How much is the exchange guard and the bonus for checks? |
| `ram16` | `H+RC` | 16k v 16k | Baseline for the next arm |
| `teacher-ram16` | `ORD:T:2+RC` | 16k v 16k | Does the oracle's gain survive better history? |
| `ram` | `H+RC` | 65k v 65k | Does `RAM1C` repeat? |
| `stack` | `POLB:2:2+RC` | 65k v 65k | What does policy V1 add to `RAM1C`? |
| `ram-real` | `H+RC+S` | 59,584 v 65,536 | `RAM1C` in memory that exists, at a 1.10x price |
| `small` | `H+S` | 65k v 65k | What does the smaller memory cost by itself? |

The 1.10x price is a guess at a first port, from the measured 6.93% for two extra non-pawn tables (C4) plus the other new keys, reads and updates. It is not a measurement.

## Added at 02:00, after the nine arms above and before any of the games below

`ram-real` scored even where +25 to +35 was expected from `ram`, so the price and the memory need separating. Starts 256-511 are untouched. Results are reported by themselves first, then pooled with the first half.

| Arm | Policy | Counts, against | Starts |
|---|---|---|---|
| `ram-price-b` | `H+RC` | 59,584 v 65,536 | 256-511 |
| `ram-real-b` | `H+RC+S` | 59,584 v 65,536 | 256-511 |

Exploratory, starts 0-255, 16k v 16k: `teacher-value` (`ORF:T:2`), `v1-16`, `soft16` and `soft64` (`POLB:2:2`, see `value.py` and `pilot.py`).

## Added at 02:44

`ram-price-b` came in at +3 [-18, +24], again below the +25 or so expected from `ram`. Two more arms on starts 256-511 separate a weaker second half from a dearer clock: `ram-b` (`H+RC`, 65,536 v 65,536) and `slow-b` (3.6 itself, 59,584 v 65,536).

Exploratory, `familyplay.py`: `fam-own`, `fam-J`, `fam-J-frozen` (256 starts) and `fam-T0`, `fam-T60` (128) at 16k; `fam-J-65` and `fam-own-65` (256) at 65k. All on starts 0-255. The networks were taught on TWIC 1538-1567; the starts come from 1570-1577.

## Added at 03:08: does the exchange rate move with depth?

`fast-b` (3.6 with 81,920 v 65,536, starts 256-511) asks whether speed gained is worth what speed lost costs.

A gain can afford a slowdown of 2^(gain / Elo per doubling), so both terms are measured at two depths, on starts 0-255: `fam-160` and `fam-65` (`FAM:J`, frozen inputs), `ram-160` (compare `ram`), and 3.6 at half its counts, `half-160` (81,920 v 163,840) and `half-65` (32,768 v 65,536). 163,840 counts is about 184 seconds on the Mac Plus. The test is whether the affordable slowdown grows from 65k to 160k, not whether the Elo does.
