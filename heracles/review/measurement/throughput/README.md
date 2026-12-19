# T1: running research games on several cores under the thermal guard

Question: today every research job gets 60% of one CPU thread. Can the laptop
run several games at once, under the same 80 °C pause rule, and how much faster
does that make research? Pre-registration: [plan.md](plan.md).

## Results (2026-12-19, 13:14–14:23 NZDT; [results.json](results.json))

**Answer: yes. Running all 12 threads under the power-saver profile (P12) is
about 10.4 times today's throughput, with the 80 °C guard never triggered.**
The plan's success test was a passing soak at 2x or better.

* In the 20-minute soak at 98,304 counts, P12 ran 18.7 M counts/s. That is
  about **5,200 deep games per hour, against about 480 today**.
* Temperature averaged 69 °C over the final 10 minutes and peaked at 75.8 °C.
  No reading was paused. Package power averaged 18 W.
* All **15,642 replayed games** across every configuration matched their
  records move for move. Running games side by side, or at lower clocks, does
  not change a single result.

Each sweep configuration ran 16,384-count games for 360 s; the table reports
the final 180 s. "Final minute" is the mean of the last 60 s. The soak row is
98,304-count games, with the final 600 s for both measures.

| Run | Profile | Workers | M counts/s | vs today's slot | Final minute °C | Peak °C | Paused | Package W | Counts per joule | Fan rpm |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B1q60 (today) | balanced | 1 (60%) | 1.73 | 0.96 | 57.4 | 66.0 | 0 | 15.1 | 114 k | 1,590 |
| B2 | balanced | 2 | 6.16 | 3.41 | 63.2 | 63.8 | 0 | 21.5 | 286 k | 2,370 |
| P4 | power-saver | 4 | 8.81 | 4.89 | 66.7 | 67.0 | 0 | 13.7 | 643 k | 0 |
| P6 | power-saver | 6 | 13.06 | 7.24 | 65.2 | 72.5 | 0 | 16.6 | 785 k | 1,100 |
| B4 | balanced | 4 | 12.80 | 7.10 | 66.3 | 67.5 | 0 | 26.7 | 479 k | 2,750 |
| **P12** | power-saver | 12 | **18.54** | **10.28** | 69.5 | 76.0 | 0 | 18.0 | **1,030 k** | 1,340 |
| B6 | balanced | 6 | 18.91 | 10.49 | 76.4 | 77.0 | 0 | 36.0 | 525 k | 3,140 |
| **P12 soak, 98k** | power-saver | 12 | **18.72** | **10.39** | 69.2 | 75.8 | 0 | 17.9 | 1,048 k | 1,300 |

**Selection, by the pre-registered rule.** Every run qualified. B6 had the
highest rate, but P12 was within 3% of it (2% lower) and 7 °C cooler, so P12 was
selected. P12 then passed the soak.

**What the numbers say.**
1. **Lower clocks do more work per unit of heat.** P12 and B6 do the same
   amount of work. P12 uses half the power, runs about 7 °C cooler on average
   and keeps the fans at about 1,300 rpm instead of 3,100.
2. **Hyperthreading pays.** Twelve threads on six cores do 42% more than six
   (P12 vs P6). The engine waits on memory a lot, so a second thread fills the
   gaps.
3. **Power-saver lets the fans cycle.** Under P12, temperature swings between
   about 66 and 74 °C on a cycle of about 3.5 minutes. There was no upward
   drift over 20 minutes. At light load (P4) the fans stayed off.
4. **A full core at normal clocks is about 1.7 slots.** B2's 3.41x over two
   workers is 1.71x per full core, against 60% of one in today's setup.

**What it means for research.** A result accurate to ±5 Elo (95%) needs about
8,900 games at 98k. That took about 18.5 hours and now takes about 1.7 hours.
At 16k it needs about 12,300 games, which now takes about 23 minutes. (The
pair-to-pair spread used here is measured in D1: about 0.29 at 16k and 0.24 at
98k per game. That gives a standard error of about 200/√pairs Elo at 16k and
170/√pairs at 98k.)

**Caveats.**
* **Conditions.** This was measured on a summer afternoon with light desktop
  use. A hotter room raises the cycle's peaks, which had about 4 °C to spare;
  the guard then pauses briefly. Fixed-count games give identical results
  either way, so a pause costs only time.
* **The desktop slows down during a run.** The power-saver profile applies to
  the whole laptop (clocks at most about 3 GHz). CPUWeight=15 still gives the
  desktop priority whenever it wants CPU.
* **The alternative is B6.** If a full-speed desktop matters more during
  runs, B6 gives the same throughput but sits at about 76 °C and 36 W with
  loud fans.

**Decision (plan.md): adopt P12 for research runs.** Start them with
`powerprofilesctl launch -p power-saver -- python -B mguard.py 1200 LOG ...`,
one worker per thread. The hold ends with the run.

## Tools

| File | What it does |
|---|---|
| [mguard.py](mguard.py) | Multi-core version of `recursive/caller/guard.py`. Same pause rule, imported from the sealed `recursive/control/thermal.py`: freeze the job at 80 °C or on sensor loss, thaw after four readings at or below 77 °C. The CPU ceiling is a parameter, enforced by the kernel on both the job's scope and `heracles-multi.slice`. CPUWeight=15 keeps the desktop ahead of research work. Logs temperature, package power, fans, clocks and CPU time every second. |
| [bench.py](bench.py) | Replays recorded D1 games (16,384 or 98,304 counts) with one pinned worker per listed CPU. Every game must equal its record, so it also checks determinism. If the guard's monitor disappears, the workers are killed. |
| [sweep.py](sweep.py) | Runs the pre-registered configurations, applies the B6 rule, selects one configuration and runs the 98k soak. Power-saver runs hold the profile with `powerprofilesctl launch`, which releases it by itself when the run ends. |
| [report.py](report.py) | Rates, temperatures, pauses, power and the selection rule; writes `results.json`. |

## Reproduce

```sh
cd heracles/review/measurement/throughput
HERACLES_TMP=/path/to/scratch setsid nohup /home/corban/chessmaster/.venv/bin/python -B \
    sweep.py runs > runs/sweep.out 2>&1 < /dev/null &
/home/corban/chessmaster/.venv/bin/python -B report.py runs
```

The sweep takes about 75 minutes. Run nothing else heavy at the same time, or
the measured temperatures and rates will be wrong.
