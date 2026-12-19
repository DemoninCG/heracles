# M7–12 · ledgers, units and reproduction

[Development plan](M7.md) · [test plan](M8.md) · [findings](README.md).
Run from `heracles/review/measurement/resolution`. These are host research
tools. The engine, application, disk and book are not part of the build.

## Read or reanalyze

The compact files are JSON compressed with gzip. Python ≥3.10 and
NumPy suffice for the archived reductions. `freeze.py` without an
argument prints the development diagnostics. `reduce.py` verifies the
published vectors, schedule and checksums and rederives the game tables,
including 512 family subsamples per budget. `apply.py film` applies all
seven instant metrics. For example:

```sh
OPENBLAS_NUM_THREADS=1 python3 -B freeze.py
OPENBLAS_NUM_THREADS=1 python3 -B reduce.py
OPENBLAS_NUM_THREADS=1 python3 -B scale.py
OPENBLAS_NUM_THREADS=1 python3 -B competition.py
OPENBLAS_NUM_THREADS=1 python3 -B stops.py report
OPENBLAS_NUM_THREADS=1 python3 -B allocate.py
OPENBLAS_NUM_THREADS=1 python3 -B sensitivity.py
OPENBLAS_NUM_THREADS=1 python3 -B radius.py report
OPENBLAS_NUM_THREADS=1 python3 -B apply.py film mobility-
```

For a different head, substitute a JSON path for `mobility-`: eight
rows of **absolute** integer parameters in X01 order. Each row has
the bias first, then the 48 side-to-move weights and 48 other weights.
Only the readout may change. The fast scores are dot products with
`film.json.gz:weights`, not evaluations after re-searching. Their
magnitudes are on different scales. Do not use a linear objective
without a trust region: it will always like more of its favorite step.
The microsecond figure is for `fast @ delta` in memory; starting Python
and loading the matrix are not included. `film.json.gz:grades` gives
the order of its seven rows, not an alphabetized list.

## Run a batch of readout edits

The remaining commands that run a chess program need the pinned
[research environment](#rebuild-the-data). Keep assertions enabled.

```sh
py=/home/corban/chessmaster/.venv/bin/python
guard=../../../recursive/caller/guard.py
"$py" -B "$guard" race.py native directions.json.gz /tmp/opencode/native-race.json.gz
"$py" -B "$guard" race.py audit directions.json.gz /tmp/opencode/audited-race.json.gz --seed 321952
"$py" -B "$guard" race.py blend directions.json.gz /tmp/opencode/full-race.json.gz
```

Replace `directions.json.gz` with a `.json` or `.json.gz` object with
`arms`, keyed by `name+` and `name-` for each comparison. A value
is `{"head": ...}` with the same 8×97 absolute integer matrix as above.
See [the original menu](directions.json.gz). The two entries may be
any two X01 readouts; use the X01 matrix for `name-` to compare directly
with X. The optional item `X` is ignored. Positive `mean` prefers `+`.
`se` is the paired standard error across 640 families in pp/root.
`by_family` gives the vector for further paired comparisons. All modes
use a 2,048-count cold chooser:

| Mode | Child pricing on disputes |
|---|---|
| `quick` | X01 4,096 |
| `native` | X01 16,384 |
| `blend` | ½ native + ¼ SF d9 + ¼ Patricia d8 |
| `coin` | ½ native + ½ one randomly chosen external judge |
| `audit` | M11 inverse-probability estimate of the blend |

Pass `--seed INTEGER` for `coin` and `audit` only. Choose it before
looking at scores. Draws are shared across the batch; use the same
seed to compare with another batch. The ordinary command reuses all
published prices; misses are shared within a batch and stored under
`added`. `benchmark` below is specifically for verifying and timing
the original menu with an empty price cache.

## Run a complete candidate program

`apply.py` also handles a candidate compiled as a shared library with
the [R05 host interface](../../../recursive/control/host.c), or a
[trial probe](../../../trials/probe.c) built with `-DRELEASE_PROBE`
against a candidate's `engine_unity.c`. The latter uses a fresh process
per root. Replace `X` below with a probe or `.so` path; `X` itself
is an exact zero check. Use `--compare file.json.gz`
to difference the **same opening families** against an earlier ledger.
The sign is new program minus reference. Keep `--external` for the
blend or omit it for native grading only. The `fork` mode has both
judges' labels already and takes no flag. `--roots-only` skips all
child searches for the dense losses and move counts. Novel submissions get
fresh prices only where the archived history+move is missing. The
output records all turns, extra prices and executable hash. Don't use
the 640 families for both optimization and final selection. `--audit`
is the sampled M11 alternative to `--external`, in `cold` mode only.
With `--compare` use the same mode, flags and seed; the summary then
compares the new program to the saved program, using the latter's
additional prices too. Stored vectors are always relative to X.

```sh
"$py" -B "$guard" apply.py cold X /tmp/opencode/x-check.json.gz --external
gcc -std=c99 -O3 -fPIC -shared -I /path/to/candidate/engine \
  ../../../recursive/control/host.c -o /tmp/opencode/candidate.so
"$py" -B "$guard" apply.py flash /tmp/opencode/candidate.so /tmp/opencode/cheap.json.gz --roots-only
"$py" -B "$guard" apply.py cold /tmp/opencode/candidate.so /tmp/opencode/rated.json.gz \
  --external --compare /tmp/opencode/x-check.json.gz
```

Compile the library for the pinned X01 host ABI, including both cache
sizes; if the candidate adds persistent state, reset it in its copy of
the host wrapper. Before reusing a library check it against fresh
processes. A compiled-in `mobility-` probe recovered all 1,280 cold
submissions and 1,320 exam submissions. A `pawns+` library recovered
all 1,280 flash and 1,280 warm submissions. Grading that library including
legality and Python bookkeeping took 2.61 and 10.11 s respectively
on the research laptop, excluding startup, with other work in the
shared slice. Timings in the forecasts are for bulk collection.

## Rebuild the data

Use the [M4 environment](../validation/README.md#reproduction) on the
research laptop, including pinned external X01 build inputs, GCC,
python-chess 1.11.2, NumPy 2.5.4 and the two local UCI engines. Keep
the `guard.py` wrapper: 60% of one logical CPU per job within the
shared one-CPU ceiling, pause at 80°C, resume after four cool samples.
Run in a scratch copy with unused output names below (the files are
exclusive-create). Keep the previous rounds' ledgers in their original
relative locations. Timings, and thus hashes of files containing
timings, change. Compare submissions, tables, labels and games.

```sh
"$py" -B "$guard" panel.py panel.json.gz
"$py" -B "$guard" directions.py directions.json.gz
"$py" -B "$guard" film.py film.json.gz
"$py" -B "$guard" searches.py turns.json.gz
"$py" -B "$guard" prices.py native native.json.gz
"$py" -B "$guard" prices.py exam exam.json.gz
"$py" -B "$guard" prices.py sf sf.json.gz
"$py" -B "$guard" prices.py pat pat.json.gz
"$py" -B "$guard" stops.py stops.json.gz
"$py" -B "$guard" rounding.py rounding.json
"$py" -B "$guard" freeze.py forecast.json.gz
"$py" -B "$guard" matches.py short short.json.gz
"$py" -B "$guard" matches.py deep deep.json.gz
"$py" -B "$guard" verify.py audit.json.gz
"$py" -B "$guard" reduce.py
"$py" -B "$guard" scale.py
"$py" -B "$guard" competition.py
"$py" -B "$guard" stops.py report
"$py" -B "$guard" allocate.py
"$py" -B "$guard" sensitivity.py
"$py" -B "$guard" race.py benchmark directions.json.gz timing.json.gz
"$py" -B "$guard" radius.py radius.json.gz
"$py" -B "$guard" radius.py report
```

## Format and measurement

* [panel](panel.json.gz): `fit` and `forecast` rows are `[R05 index,
  leg, full UCI history, old score, later score or null, fallback]`.
  The later score averages old submissions 10 and 11 plies on, signed
  for the mover. Thirteen missing later labels contribute zero. The
  source games are public 1,536-count X–L games. Selection enriches for
  live, close early/middle positions and the six-ply exclusions favor
  unusual openings. There are two roots per family; keep both together.
* [directions](directions.json.gz): `arms` holds the exact heads; `report`
  gives training/check RMS, projection leakage and rounding error in cp,
  repeatability and previous-axis cosines. [visits.h](visits.h) samples
  evaluator cache misses, not all leaves. [directions.py](directions.py)
  reconstructs all raw integer scores from FENs; it fits with residualized
  squared activations, ridge .002 × sample size. A direction named for
  a chess feature is the linear fit to that feature, not an implementation
  of it. No labels from a grader are used to select these directions.
* [turns](turns.json.gz): by mode and player in forecast order, `[move,
  score, depth, count, optional [last move, score], optional [prior
  move, score]]`. History starts from the initial board. `flash` and
  `cold` are empty-state searches at 512 and 2,048 counts; `warm` uses
  [M4](../validation/M4.md)'s two preceding own turns with forced moves
  and 4,096 counts. Budget edits multiply these too. In the three
  builds only, [searches.py](searches.py) replaces the compiled-in
  output bias with the RAM copy and [seat.c](seat.c) installs both
  the integer LUT and bias before a full R05 reset. The independent
  probes use compile-time heads.
* [native](native.json.gz), [sf](sf.json.gz), [pat](pat.json.gz):
  `prices` are indexed by full history **including** child move, not
  FEN. Each price is `[child cp, mover expectation, depth, work, tag]`.
  Native has separate maps at 512, 4,096 and 16,384. `roots` are
  pre-move; native stores a submission, the others a price with cp
  from the current mover's perspective. `sf` records WDL too. `sf`
  and `pat` each use one thread, 8 MiB and a fresh UCI game per call.
  [exam](exam.json.gz) records the fixed sibling histories and each
  contender's answer on each child. [film](film.json.gz) stores both
  the compressed map and per-opening answers for reproducibility.
* [forecast](forecast.json.gz): see [meters.py](meters.py) and
  [freeze.py](freeze.py). Values relative to X, gaps + minus − in
  `names` order, nominal SEs on 640 families. `equal` uses a ratio
  and its first-order SE, with exact ratios recomputed for subsamples.
  `old` gives M4 edited-vs-edited return, correlation with each edit's
  return against the other seven, strict split agreements out of 28,
  then RMS of **new** gap/SE. `cost` models wall seconds by observed
  mean cost per kind of call: `first` for X plus a new edit, `batch`
  for X plus 16, `marginal` for one more program with prices already
  cached. Only the union of needed children is billed. `labels` is
  distinct billable children, `calls` submitted roots per program
  excluding warmup. The film batch includes extraction; the source
  games already existed. Excludes builds, loading, auditing, analysis
  and orchestration. Different engines' node counts aren't equivalent.
* [short](short.json.gz) and [deep](deep.json.gz): `[a,b,index,ten
  moves,[game with a White, game with b White]]`; games are `[White
  points,end reason,list of [UCI,mover score,depth,count]]`. `seconds`
  includes rule checks and player setup; `total` includes compilation
  and independent probe checks. [verify.py](verify.py) is a separate
  audit. [results](results.json) has all intervals in pp, with methods
  keyed as above. `linear` gives the pooled margin per RMS grade gap,
  using signed weights, not the payoff to a binary pick. Negative
  `reliability = 1 − Σ SE²/Σ gap²` means no excess squared signal detected
  over estimated sampling noise. `curve` gives the conditional return
  for a smaller forecast set, plus the mean squared expected pick sign
  over resamples (zero signifies unstable or tied predictions). These
  subsamples do not create new game data or independent menus.
* [scale](scale.json) uses only M4 outcomes to fit a through-zero,
  nonnegative scale per rule. The reported gain in squared loss against
  zero uses `mean(2 × predicted × observed − predicted²)`. Its interval
  is conditional on the old scale. [stops](stops.json.gz) adds
  submissions in increasing count order at every M9 stop and a small
  list of novel child prices. [rounding](rounding.json) includes the
  linear, table and integer projection gaps in that order for every
  axis. M10 needs the same external X01 build to regenerate.
* [competition](competition.json): additional [conditional comparisons](competition.md).
  The direct-game curves are exact averages over all subsets of the
  observed 32 pairs per axis, counting subsets by the number and sum
  of pair results. The intervals there describe uncertainty about the
  resulting **average policy** over high-work openings. They exclude
  the extra variation of drawing one small short tournament. Positive
  differences favor the named rule over short play.
* [Allocation](allocate.json) compares full, complementary coin, shared,
  independent and fitted policies. Parameters are `[s,p,h,a,b]`:
  probability of SF, Patricia, both, then the two regression coefficients
  for native price. [Timing](timing.json.gz) includes **incremental**
  stage times, cumulative cache counts and all paired vectors. Only this
  benchmark omits the repeated records after matching the archive.
  [Sensitivity](sensitivity.json) includes a separate randomization of
  judge assignments plus descriptive linear departure-rate adjustments.
* [Radius](radius.json.gz) stores additional cold submissions indexed
  by signed nominal radius and name, with new 16k labels under `added`.
  At 0 and ±16 use [turns](turns.json.gz); away from ±1, ±4, ±8 the
  additional interior stops cover the first 160 roots only. In the
  [reduction](radius.json) `gap` and `nonlinear` give mean and SE.
  `smooth.counts` are total counts per root for the endpoint pair and
  the average adjacent pair. For both M9 and M12 the work charge is
  `left_count + right_count + (left_move != right_move) ×
  (left_child_count + right_child_count)` at each root. The M9 totals
  over roots and mean over 32 possible starts are 19,746,824 for
  endpoints and 5,945,350.0625 for adjacent stops.
