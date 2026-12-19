# Measurement notes · 18 December 2026

Support for [round table entry 3](../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md).
M1–2 are exploratory diagnostics on exposed development panels. No
game was played and no engine was selected in those pilots.
**[M3–6: validation against actual points](validation/README.md)** follows
up with new games and a [reusable program screen](validation/screen.py).

## M1 · Decision grades and audited forecasts

[Pre-run questions and gates](plan.md) · [fork collector](collect.py) ·
[timed-game reducer](clocks.py) · [portable analysis](analyze.py) ·
[results, including all intervals](results.json).

### M1A · A four-way search, two judges

The first 1,280 rows of [children.json.gz](children.json.gz) use
[R04's warm forks](../../recursive/control/depth.h) in the order
X01, flat, fewer counts, more counts. “Flat” means −4 cp to **new**
neural evaluations above phase six ([hook](../../recursive/trace.py#L18));
it does not translate a whole cache. Fewer and more are 90,112 and
106,496 counts. The other 256 rows use X01, [A](../../recursive/control/evidence/alpha.patch),
[R](../../recursive/control/evidence/retry.patch), both. A reduces depth
after raising alpha; R changes the depth of a retry after a reduced
search. Everything except the budget contrast uses 98,304 counts.

Each row is `[key, four submissions, prefix]`. Keys are opening pair,
leg, post-opening ply. Submissions are UCI move, mover score, depth,
counts. Prefixes start with ten imposed plies. The four searches start
from the same [snapshot](../../recursive/trace.c#L78) for that leg,
including histories, age, accumulators and caches. Prior searches were
X01 at **60+1**. Sampling was one random eligible turn per leg from
the first 56 post-opening plies ([reader](../../recursive/lab.py#L53)).
Neither panel represents late conversion play or a full 40/2 trajectory.

For the A/R panel the new runtime-masked host probe reproduced all
7,128 historical submissions and all 768 archived X/A/R forks exactly.
The 895 distinct children needed for both panels were keyed by the full
move string, including the candidate move. `prices` records child-side
cp (mate mapped to ±10,000, null for a rule outcome), **parent** expected
score, reported depth, nodes and scoring method. Stockfish d15 used WDL,
Patricia d12 a logistic conversion with 400 cp per decade of odds.
Both used one thread, 8 MiB hash and a fresh UCI game for each child.
We checked the last score message for bounds, not a union of earlier
messages. A difference in scale is not a difference in reliability.

| Contrast | Changed | σ for 3× | SF σ | Pat σ | SF mean [approx. 95%], pp | Pat mean, pp | Opposite signs | SF top five |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Flat − X | 302/1,280 | 7.44 | 15.37 | 4.24 | +.458 [+.050,+.867] | +.073 | 49 | 17% |
| More − fewer | 52/1,280 | 17.93 | 17.64 | 3.29 | +.045 [−.149,+.238] | −.001 | 10 | 60% |
| A − X | 61/256 | 7.41 | 8.16 | 3.61 | −.292 [−.786,+.202] | +.038 | 13 | 87% |
| R − X | 59/256 | 7.53 | 11.25 | 4.39 | −.288 [−.951,+.375] | −.085 | 7 | 84% |
| AR − X | 58/256 | 7.59 | 16.01 | 4.40 | −1.247 [−2.208,−.287] | −.093 | 8 | 74% |
| AR − R | 59/256 | 7.53 | 12.91 | 3.83 | −.959 [−1.748,−.170] | −.009 | 5 | 92% |
| AR − A | 67/256 | 7.07 | 14.00 | 3.65 | −.956 [−1.839,−.073] | −.131 | 11 | 85% |

The joint move was absent from **all three** other cells 25 times.
Thirteen of these were on roots where X, A and R agreed. For example,
on `742/0/41` only AR played `g7g5` instead of `f6g4`. SF valued
the change at −50.10 pp; Patricia at −0.58. The interaction
`(AR−R)−(A−X)` averaged −.667 [−1.600,+.265] for SF and −.046
[−.352,+.260] for Patricia. The average of the two A effects
was −.625 and +.015 respectively. We cannot distinguish a real
interaction in **mean grade** from sampling variation here.

**M1A gate:** drop the 3× planning assumption for SF on flat and
all five A/R contrasts. The extra-count contrast just squeaks under
the threshold and five changes account for 60% of its squared signal.
None of the Patricia rows exceeds its threshold. **Post hoc sensitivity**
([rescale](analyze.py)): keep the same SF searches, replace only the
non-mate WDL mapping with `1/(1+10^(child_cp/400))` for the mover.
For A−X this changes σ from 8.159 to **4.927** and the unconditional
mean from −.292 to **+.031**. That would pass the variance gate with
no new evidence. This is a reason to require calibration, not to pick
a new map on these data.

The collection took 122 s for setup and forks, 440 s for SF
(93,768,384 nodes), 159 s for Patricia (66,309,333 nodes), peak
66.6°C sampled. This excludes the original searches and training
archives. Calls were serial, wall times include throttling.

### M1B · A lottery for finishing the game

[clocks.json.gz](clocks.json.gz) reduces three existing cyclic 40/2
[selection matches](../../../reports/Heracles%20architecture%20trials.md#cyclic-402-selection)
to `[Y, total ticks, mark40, mark80, mark120]` per pair. Each mark is
`[ticks spent, SF forecast, own forecast]`. Count absolute plies,
including the ten free plies. At these marks White is to play. Sign the
two latest search scores for White, average and convert logistically
for the own forecast; use archived SF d15 expectations for the other.
Orient both to engine zero and average legs. Finished games keep their
actual points. The reducer verified the concatenated match hashes, label
hash, quarter scores, guest tick totals and all nine published SF means.
The samples share 96 openings (94 wider families); do not pool them.

| Match (engine zero first) | Final pp from 50% | Spent at 40 / 80 / 120 | Best SF gain at 40 / 80 / 120 | Best own gain at 40 / 80 / 120 |
|---|---:|---:|---:|---:|
| Sprint vs S | −9.90 | .246 / .537 / .772 | 1 / 1.020 / 1.057 | 1 / 1.003 / 1.010 |
| SprintAD vs S | −3.65 | .237 / .515 / .732 | 1 / 1.013 / 1.063 | 1 / 1.008 / 1.018 |
| SprintAD vs Bsafe | +6.51 | .222 / .494 / .718 | 1 / 1.002 / 1.001 | 1 / 1.000 / 1.014 |

At ply 120 in SprintAD vs S, the SF forecast's mean squared error
was only 8.6% of pair variance. But 73.2% of ticks had already gone.
Continuing 50.7% of pairs optimizes the product below at **1.0632×**.
Even that includes no grading or resumption costs. **Drop uniform
continuation** under the 1.25× gate. These are empirical calculations
on exposed games; rare reversals, a new opponent or a new time control
can change them. No general claim about selective adjudication follows.

The `s_counts` vector covers all 13,436 S turns in Sprint vs S. The
10th percentile / median / 90th percentile were 39,983.5 / 79,942.5 /
158,496.5 counts; mean 89,030. Of these, 9,922 fell outside [80k,120k],
including 108 returns of one count. S is the historical comparator,
**not** X01. The spread is evidence against expecting a single budget
to reproduce timed play, not evidence of a particular ranking reversal.

### What the units mean

* A **decision change** is a different submitted move, not a score change.
  Price both legal children for the original mover, subtract, multiply by
  100. The conditional SD includes ties in grade on different moves. The
  mean and interval include all unchanged moves at zero. The last two
  columns of each `mean_ci` use 1.96 SE of opening-pair averages. These
  are descriptive, pointwise approximations; very few outliers can move
  an entire interval. `top5_share` uses squares about **zero**, not the
  mean. `opposite` requires strictly opposite signs; two zeros do not
  count as agreement.
* `sigma_3x = 42 / sqrt(3 × 45 × changed/roots)` is entry 1c's
  break-even SD for a threefold gain using its assumptions. This is a
  sensitivity calculation, **not** an estimate of efficiency. A flat
  predictor wins it trivially.
* A **game pair** is one opening with colors exchanged. `Y` is engine
  zero's mean score over both legs. With an early forecast `P` and an
  independent Bernoulli `I` of probability `p` to finish both legs,
  `T = P + I(Y−P)/p` has conditional expectation `Y` even if `P` is
  badly biased. Conditional variance is `(1/p−1)(Y−P)²`. The two possible
  observations are `P` and `P+(Y−P)/p`; the latter can be outside [0,1].
  Do not clip or feed these to a pentanomial game test.
* Write `m = mean((Y−P)²)/var(Y)` and `f` for the aggregate fraction
  of guest ticks already spent. By total variance, the ratio of expected
  cost × variance to finishing every game is
  `(f+(1−f)p)(1+(1/p−1)m)`. Differentiate: choose
  `p = sqrt(f m / ((1−f)(1−m)))` if `m < 1−f`, otherwise 1.
  `gain` is the reciprocal at this optimum. This treats each 96-pair
  ledger as an empirical population, not 96 new independent tests.
  The estimate uses knowledge of the final results to choose `p`, not
  to choose which pairs are completed. Actual use would freeze `p` first.
  A selective audit would need a positive recorded inclusion probability
  at every prefix and the corresponding weight. Ordinary fixed sample
  uncertainty estimates need revision if adaptively stopping.

## M2 · From training examples to a program perturbation

[Pre-fit plan and gates](modes.md) · [fit and integer check](modes.py) ·
[measurements and source hashes](modes.json). Uses the old **Bcheck FE**
training visits, not X01 game states. See the [sampling hook](../../trials/replay.h#L66),
[grade alignment](../../trials/fit.py#L30) and [integer rules](../../trials/integer.py#L66).
The old 68000 EP bug isn't involved in these host feature calculations.
The question is representation, not whether a particular shift wins games.

The two fits used 6,394 / 6,379 rows from 484 / 483 root IDs; compare on
6,488 rows from 487 other root IDs. Different IDs need not mean independent
chess positions. In each fit use the same 97 columns for all targets.
The intercept and 96 coefficients are added across the observed buckets,
each as a correction to that bucket's original parameters. Each direction
was deliberately made 4 cp RMS on its training split. A large response
alone is therefore meaningless. We checked the unmodified integer score
against all 19,261 cached `raw` scores before testing the shifts.

| Training residual | Cosine | Partial cosine | Residual RMS, cp (0 / 1) | Integer error RMS, cp (0 / 1) |
|---|---:|---:|---:|---:|
| Consensus minus FE | .9394 | .5891 | 1.43 / 1.44 | .432 / .441 |
| Same, cleaned first | .5068 | .5046 | 3.94 / 4.08 | .438 / .435 |
| Mapped SF minus Patricia, cleaned | .7474 | .7488 | 4.06 / 4.16 | .441 / .433 |
| Contested vs reservoir, cleaned | .1280 | .0064 | 3.77 / 3.88 | .437 / .440 |

Cosine compares the vectors of **actual changes in raw integer outputs**
from the two fits. Partial cosine and residual RMS project out bucket
constants and common linear raw-score and material terms from those
vectors, using only comparison-set inputs. Integer error compares the
actual change with the continuous prediction, before projection. This
does not remove nonlinear calibration or interactions with phase.

The teacher contrast clears the engineering gate. The cleaned consensus
barely clears; the uncleaned consensus mainly moves the controls. The
sampling contrast fails despite quantizing just as well. That contrast
asks for *one board function* shared by the two sampling schemes; it
doesn't test whether sampling differently helps full training. A stable
teacher disagreement can encode a difference of style or an error
shared across both splits. We haven't established which direction,
if either, to take.

## Algebra check for the proposed screen

Use four corners X, A, R, AR, coded as `(−,−), (+,−), (−,+), (+,+)`.
For a corner `u`, let `F(u)=(a,r,a*r)`. In each opening pair compare
two distinct corners `u,v`, and use the design row `(F(u)−F(v))/2`.
Each unordered comparison has two nonzero coordinates. Putting equal
weight on the six comparisons makes the three columns orthogonal with
mean square 2/3. No design with these two-player comparisons can raise
the smallest of the three mean squares: their sum is at most two.
This is a statement about exposure, assuming equal noise for the
precision calculation. It is not optimality for every question.

Cross each comparison with all 16 assignments to four other signs,
opposed between the players. The resulting 96-row block has diagonal
`X'X = (64,64,64,96,96,96,96)` and all off-diagonals zero. A direct
enumeration check, with a toy response in which **either** single
switch is worth 8 but the combination is worth zero:

```python
from itertools import combinations, product

def F(u):
    a, r = u
    return a, r, a*r

def utility(u):
    return 8 if u[0] != u[1] else 0

rows = []
for u, v in combinations(product((-1, 1), repeat=2), 2):
    d = tuple((a-b)//2 for a, b in zip(F(u), F(v)))
    for rest in product((-1, 1), repeat=4):
        rows.append((d+rest, utility(u)-utility(v)))
for j, norm in enumerate((64, 64, 64, 96, 96, 96, 96)):
    for k in range(7):
        assert sum(x[j]*x[k] for x, y in rows) == (norm if j == k else 0)
    assert sum(x[j]*y for x, y in rows)/norm == (-8 if j == 2 else 0)
assert all(y == 0 for x, y in rows if x[0] and x[1])  # complementary only
```

In actual use randomize the assignment to openings and swap whole
seats at random, including the extra signs. Reverse colors for each
comparison. The toy Y is a difference in scalar utility. For real
antisymmetric matchup means `m(u,v)` averaged over the background
assignments, the least-squares corner scores are
`U(u) = sum_v m(u,v)/4`, including `m(u,u)=0`. To see this, differentiate
`sum_{u<v}(m(u,v)−U(u)+U(v))²` with `sum U=0`. The fitted coefficients
are `sum_u F(u) U(u)/2`. In particular `2β_AR = U(AR)−U(A)−U(R)+U(X)`.
This is a contrast against a defined mixture; cycles such as
`m(X,A)+m(A,R)+m(R,X)` need not vanish. The six actual matchup
estimates are worth keeping. A straight game of the frozen package
against the intended opponent measures something else.

### Source check before a persistent UCI implementation

Inspection of `heracles/engine/` **inside** the [pinned X01 build](../../recursive/lab.py#L42)
(manifest `b3184697c16948766783e76e2230b2788f4c3d9d1bd7bb20e6298b2823f303e2`):

* `uci.c:211–213` handles `ucinewgame` with `tt_clear(); search_clear_state();`.
  `tt.c:89–94` clears the main table; `search.c:100–108` resets search
  heuristics and the last score. Neither clears `g_eval_tt`.
* `board.c:78–82,199` and `eval.c:62–82` initialize only once.
  `eval.c:321–341` returns a hit in `g_eval_tt` before calling the
  neural evaluator. Neither the index nor the tag identifies the net.
  See also the [separate repair](../../../reports/Heracles%20architecture%20trials.md#L17).
* `search.c:149–190` checks the count limit at multiples of 64.

Thus an evaluator changed in place between games could inherit cached
scores from its predecessor. This is a hazard for the proposed harness,
not a demonstrated effect on past results. M1 used a new process per
leg and restored both tables within a leg.

## Reproduction

From this directory, run `python3 -B analyze.py` (Python ≥3.10). It
checks both portable M1 ledgers against the analysis in `results.json`
and their embedded script pins. To regenerate the source ledgers on
the research laptop, use new filenames:

```sh
py=/home/corban/chessmaster/.venv/bin/python
guard=../../recursive/caller/guard.py
"$py" -B "$guard" collect.py /tmp/opencode/children-repeat.json.gz
"$py" -B "$guard" clocks.py /tmp/opencode/clocks-repeat.json.gz
"$py" -B "$guard" modes.py /tmp/opencode/modes-repeat.json
```

The fork collector requires [pinned X01 inputs](../../recursive/lab.py),
GCC, python-chess and the two [local engines](../../trials/judge.py).
It further caps the worker at 35% of one CPU. Compare decompressed data
excluding wall times (`seconds`). The other two reductions use the
local `heracles/build/push` archives, including `sample.json` and
`visits.npy` for M2; the small M2 fits also need NumPy. M2's metrics
and hashes are archived, not the original feature and teacher datasets.
The [shared guard](../../recursive/caller/guard.py) uses an 80°C pause
and four cool samples at or below 77°C.
