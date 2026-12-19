# T1: multi-core throughput under the thermal guard (pre-registered)

Written 2026-12-19 before any sweep result was read. A 20-second, 2-worker
smoke test (54 games, all identical to their records) checked the tooling only.

## Question

Today every research job runs on 60% of one logical CPU (`guard.py`), about
1.8 M search counts per second: a 98,304-count game takes ~7 s. The laptop
(Ryzen 5 4600H, 6 cores / 12 threads, two 3-core clusters) has more cores.
Can several run at once while the same 80 °C pause rule stays in force, and
does the "power-saver" profile (lower clocks, less heat per unit of work)
buy more total work than running fewer cores at full speed?

## Tools

- `mguard.py`: the sealed guard's pause rule and sensor code, unchanged
  (freeze at 80 °C or on sensor loss, thaw after four readings at or below
  77 °C, one-second period), with a kernel CPU ceiling sized to the job on
  both the job scope and `heracles-multi.slice`; CPUWeight=15 keeps the
  desktop ahead. Logs temperature, package power, fans, clocks, CPU time.
- `bench.py`: W worker processes, each pinned to one logical CPU, replay
  recorded D1 games (descent `mid`+`calib-mid` at 16,384 counts; `deep`+
  `calib-deep` at 98,304 counts). Every replayed game must equal its record
  exactly, so this is also a determinism check under parallel load.
- Power-saver runs hold the profile with `powerprofilesctl launch`; the hold
  ends when the run ends, and the machine returns to "balanced" by itself.
  No root, no persistent setting.

## Sweep (16,384-count games, 360 s each, 45 s idle between, in this order)

| Name | Profile | Workers | CPU ceiling | Pinned CPUs |
|---|---|---:|---:|---|
| B1q60 | balanced | 1 | 60% | unpinned (today's setup) |
| B2 | balanced | 2 | 200% | 0, 6 |
| P4 | power-saver | 4 | 400% | 0, 6, 2, 8 |
| P6 | power-saver | 6 | 600% | one thread per core |
| B4 | balanced | 4 | 400% | 0, 6, 2, 8 |
| P12 | power-saver | 12 | 1200% | all threads |
| B6 | balanced | 6 | 600% | one thread per core; run only if B4 is eligible with its final-minute mean at or below 75 °C |

## Measurements (`report.py`)

- Rate: over the final 180 s, the sum across workers of counts per second of
  games that started and finished inside the window. Pauses count against
  the rate.
- Temperature: guard reading (hotter of CPU and ACPI sensors); mean of the
  final 60 s; peak; number of paused one-second readings in the window.
- Also reported: package power (PPT), counts per joule, fans, clocks.

## Selection rule

Eligible: every replayed game identical, no paused reading in the final
180 s, final-minute mean at or below 77 °C. Select the eligible run with the
highest rate; if others are within 3% of it, take the coolest of those.

## Soak

The selected configuration then runs 98,304-count games (`deep` stage) for
1,200 s. It passes if every game is identical, no reading is paused in the
final 600 s, and the final-600-s mean is at or below 77 °C. Its rate over the
final 600 s is the headline 98k throughput.

## What counts as success

Adopt multi-core running for research if the soak passes and its 98k rate is
at least 2x today's slot. Report the result either way, with the
temperatures, so the operating point is a deliberate choice.
