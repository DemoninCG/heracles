# Recursive evaluator experiments on Heracles X01

*The raw data of these experiments (files over 100 KB) was removed on 2026-12-25; reports, scripts and small result files stay. Links to a missing file point to it in commit `bb20b45`: `git checkout bb20b45 -- heracles/recursive` brings everything back.*

**2026-12-18 · Keep the backtrace; close this readout.** R02 scored
491/1,024 against X01 at 60+1 on Max Plus, **−14.3 relative Elo
[−32.2,+3.6]**. No demonstrated improvement. Backtracing made it
13.3 times as likely to find a move-changing intervention in the
held-out sample, but only 283 of 624 predicted switches survived
whole-search use. The next unit to train should be a *shared operation
wherever it runs*, with the actual search rerun for each alternative.

Start with [the original question and rationale](ORIGIN.md), written before
the first run. These experiments test whether we can learn both a program
and the discrete functions inside it from the consequences of chess errors.
The unit of deployment here is a replacement for part of the **readout**.
The 48 learned projections, mirrored views, phase routing and original
search remain the substrate. A whole-network replacement is a longer-term
goal.

## R01 · find a value worth changing

[Plan](R01.md) · [trace generator](trace.py) · [restore and intervene](trace.c) ·
[prices](price.py) · [fit evidence](evidence/fit-summary.json) ·
[tune evidence](evidence/tune-summary.json)

The X01 match supplies **histories**, not new games. Replay just X01's own
searches at their observed stops, feeding both players' actual moves. From
two previous searches onward, fork at each turn, up to 26 forks per leg.
Use at most 1,536 counts per test search, and separately 16,384 for an
auxiliary preference. The state copy includes the board and piece-list
order, neural stack, search context, previous scores and histories, both
caches and age. Every original submission must reproduce after the forks.

Each new middlegame NNUE write gets a serial number. Follow that number
with the score, reversing its sign on negation. Copy it on backing up a
better child, on a cache write, and when returning a stored value. If
a protected TT slot changes only its move, leave the stored **score**
tag alone. Maintain a separate tag for the last completed result and
for partial-iteration salvage. Unknown, earlier-turn and non-neural
sources have tag zero. This accounts for *where the value came from*;
it does not assert that no other information contributed to the choice.

Intervene **at production**, before caching, once per replay. The zero
intervention must reproduce the full result. The script checks the
producer's key, count, iteration, ply, perspective and score. Separately,
decode the weights and reconstruct all 96 clipped addresses, material
and integer output from the producer board. Control: another writer
with the same iteration and side, different key. Neither selected by
what happens after intervention. An edit can change which lines are
searched, not only their ranking.

| History split | Forks | Traceable | Matched | Move changed by either ±48, targeted / control |
|---|---:|---:|---:|---:|
| Fit | 33,021 | 21,220 | 21,209 | 5,382 / 369 |
| Tune | 6,616 | 4,127 | 4,125 | 1,108 / 76 |
| Check | 13,200 | 8,596 | 8,590 | 2,151 / 162 |

All 56,933 historical X01 submissions through the chosen cutoffs reproduced.
52,837 forked turns, 33,943 tagged producers, 305,449 intervention and
control replays including zeros. The signed tag ignores earlier-turn
sources, deliberately leaving some submitted scores unexplained.

This is sensitivity. In fit, 1,558 decisions could be brought into
agreement with the deeper search and 2,127 could lose agreement. On
465 decisions **both** ±48 edits caused the same switch away from the
original move. Threshold distance or a single derivative would miss some
of these effects. Evaluate every distinct submitted child symmetrically
from the real history, cleared Stockfish d10. Prices are root-side WDL
expectation differences. If no move changes, all seven values are zero.

## R02 · turn interventions into programs

[Plan](R02.md) · [signals](signals.py) · [synthesis](fit.py) ·
[models](evidence/models.json) · [growth log](evidence/growth.json.gz) ·
[pre-check decision](check.md) · [deployment](replay.py)

Inputs are three-bit signals; a table can produce another three-bit
signal. Train against the seven observed interventions. Clip each change
in teacher utility to ±0.15 for fitting only, subtract 0.000016 per cp
of movement per sample, and charge a fixed 0.025/0.050/0.085 per active
outer cell for shifts of 4/16/48 cp. This modest penalty and the choice
of signals are exploratory. Report raw, unclipped outcomes. No mapping
from the fitting penalty to hardware time or Elo is assumed.

**How a program learns.** For a candidate `out[inner[a,b],c]`, gather
the seven outcomes by `(a,b,c)` into a 64×8×7 array. With `inner`
fixed, gather the outcomes per outer address and take its best output.
With `out` fixed, for each of the 64 addresses test all eight possible
intermediate codes over all contexts. Each step maximizes the specified
fixed-data objective for its block. Check monotone improvement. Try the
pair's standalone answer and the two identity projections as initial
codes. Stop on a plateau, stable codes or eight sweeps. No optimality
claim for the full circuit or for simultaneous deployment.

**How the structure grows.** Score all 6,105 pairs among 96 hidden and
15 named inputs, keep the 32 highest penalized fits in each vocabulary
(hidden only, enriched), refit parameters leaving out each fourth
opening group, rank on held-out penalized utility. Promote the top two
pairs of each vocabulary into trainable modules. Try every remaining
third input in that vocabulary, refitting both tables. The folds guide
structure search; they are not independent validation. Both vocabularies
found the same pair and triplet. The third signal, q5, was nonzero at
only 195/21,220 fit sites. The added table mostly remaps the joint code
of q24 and q80; the trained pair and triplet differed at 783 fit sites.

Controls: single lookup; separately trained pair; fixed-seed random
triplet; `mat,pos,phase`; uniform −4 cp; same triplet trained by deeper
X01 agreement (`self`) or static scores (`point`); ordinary regularized
refit of the existing phase-specific squared-activation readout (`ridge`).
The last two regress on one quarter of the static Stockfish d8 residual
clipped first to ±96 cp. Static estimates use the producer board with
reset clocks and no game history. Child grades use the full history.

**AI inputs.** [Prompts and ledger](evidence/authors/) ·
[reissued transports](evidence/authors-reissue/) · [routing](evidence/routes/).
OpenAI Sol and Astra each supplied one general and one latent-feature
wiring, no tools. Same fitter. All four used the same lane in opposing
views, conditioned on score, material or positional residual. All used
the prompt's example active lanes: a possible anchoring effect. The
deterministic search used **different** lanes across views. Three
ModelNotFound errors were preserved; the identical requests succeeded
on explicit reissue. Jev, Gemini Decision 2 and Astra each saw the
same menu in two orders before any all-site outcomes. The fold rule,
Gemini and Astra picked the deterministic circuit in both orders;
Jev picked Sol-general then the deterministic circuit. The latter had
two identical slots (raw and mixed). One menu with duplicated options
cannot establish a best model. The program search screened thousands of
wirings; the writers got two proposals each. These are complementary
methods with very different budgets.

**What transfer means.** Rerun the same 1,536-count fork, now changing
*every* newly computed middlegame evaluation. Existing X01 history and
cache contents remain warm. Compare against the move predicted by the
one-site experiment and against unmodified X01. On tune, 314 predicted
changes became 147 identical switches, 91 returns to the original move
and 76 third moves. Another 794 changes occurred where the local model
predicted none, and 230 where we had no tag. Thus 1,100/1,247 changed
moves lay outside the predicted switches. This is a major distribution
shift. Evaluate fresh games with the program installed from the start.

### Held-out public histories · no refit

[Full result](evidence/check-summary.json) · [decisions](evidence/check-all.json.gz) ·
[prices](evidence/check-more.json.gz) · [accounting](analyze.py).
13,200 decisions on 256 opening families. No full game-prefix overlap
with fit or tune. Eight of 8,596 traceable producer boards recurred in
fit (first four FEN fields). This is a held-out part of a public archive.

* **The backtrace generalizes as a sensitivity test.** 2,151 of 8,590
  matched decisions could be changed at ±48 versus 162 at the control
  site: 25.04% vs 1.89%, difference +23.15 percentage points
  [22.16,24.14]. The wider grid affected 2,348/8,596. Choosing with
  hindsight among the seven options gave a +1.467 pp ceiling on this
  sample; choosing the worst gave −1.515 pp. This includes grader noise
  and selection over actions. There were 340 potential ≥0.10 improvements
  and 378 potential ≥0.10 losses. Merely matching 16,384-count X01 could
  repair 674 disagreements but break 858 agreements.
* **The learned changes did not reliably improve decisions.** Percentage
  points of root-side expected score per decision, symmetric Stockfish
  d10. Local is the single intervention at the traced producer, denominator
  8,596. All is a fresh search with the program on every new evaluation
  above phase six, denominator 13,200. Changes and gain/loss counts (≥0.10)
  are for All. Intervals use opening-cluster uncertainty; only raw vs
  X01 was the primary diagnostic. No multiplicity correction.

| Program | Local | All [95%] | Changed | Gains / losses |
|---|---:|---:|---:|---:|
| Single q4 | +.027 | +.029 [−.085,+.142] | 1,294 | 193 / 187 |
| Pair q24,q80 | +.055 | +.004 [−.135,+.143] | 2,364 | 346 / 344 |
| **Raw / mixed q24,q80 → q5** | +.052 | **−.054 [−.184,+.076]** | 2,414 | 334 / 355 |
| Random | +.021 | −.007 [−.143,+.128] | 2,234 | 328 / 340 |
| Sol general | +.048 | −.124 [−.271,+.023] | 2,276 | 331 / 377 |
| Astra general | +.121 | −.137 [−.281,+.007] | 2,414 | 343 / 386 |
| Sol latent | +.020 | −.146 [−.284,−.008] | 2,534 | 337 / 376 |
| Astra latent | +.036 | −.117 [−.255,+.021] | 2,485 | 326 / 396 |
| Hand | +.093 | +.068 [−.069,+.204] | 2,070 | 333 / 311 |
| Point | −.011 | +.028 [−.032,+.089] | 447 | 68 / 61 |
| Self | +.042 | −.015 [−.164,+.133] | 2,197 | 325 / 332 |
| Ridge | — | +.036 [−.058,+.129] | 1,165 | 153 / 155 |
| Flat −4 | +.058 | +.069 [−.034,+.173] | 1,207 | 169 / 157 |

Raw vs its separately fitted pair: 423 changed submissions, −.058
[−.110,−.006] pp. Adding the third signal and refitting the code was
unhelpful in this diagnostic. Astra general illustrates the transfer
problem: the best one-site point estimate became a negative all-site
estimate. The cheap constant rival was competitive with all of these.
The four AI proposals are related, not four independent trials.

**Secondary grade correction.** Patricia d9 on all 2,414 disagreements.
The archived `check-summary.json` review is superseded: python-chess
merges successive UCI messages and a lower/upper-bound flag can stick
to later exact scores. [review.py](review.py) replayed all 4,828
searches, verified the same score, depth, count and utility, and read
each score message separately. 3,681 had a bound somewhere; **zero**
had one on the final message. [Corrected result](evidence/final-flags.json.gz):
−.023 [−.070,+.024] pp on the historical logistic scale, 126/145 large
gains/losses, 410 strict direction disagreements with Stockfish.
Stockfish returned no bound tags in the R01/R02 ledgers. Preserve the
old and corrected reviews; neither determines promotion.

### A collision between requirements, and a trap

[Annotated PGN](witness.pgn) · [Replay with the actual path stack](witness.py) · [boards, paths and
reviews](evidence/witness.json). Two post hoc tune examples with the
**same three input codes (7,5,0)**. Both received −48 cp from raw. Both
changed to the predicted move on full adoption. We picked them because
the cheap grades and deeper X01 indicated opposite consequences.

* Pair 683, leg 1, ply 15 (zero based after the prefix). Black's
  `13...Bf5 14.Be2` led to the actual −28 cp stand pat, count 294.
  Just −4 cp there sent Black to `13...Nf5`. Stockfish d10 went
  .0275 → .4625; d15, d19 and Patricia d12 also preferred the knight.
* Pair 734, leg 1, ply 35. `23...Bg3 24.Bf3 Rxh1 25.Bxh1` led to
  +149 cp, count 1,088. Only −48 switched Black to `23...Bf4`.
  Stockfish d10 went .9665 → .1770, apparently disastrous. **Both**
  d15 (+160 → +193) and d19 (+181 → +260) preferred the new move.
  Patricia d12 still preferred the original (+81 → +47).

A procedure that grows a new feature to fix every label collision
would take this one as strong evidence. It may be fitting the grader.
These two lines are witnesses to mechanism, not estimates of prevalence.

## R03 · why a local change fails to transfer

[Post hoc plan](R03.md) · [replay](persist.py) · [counts](evidence/persistence.json)
· [all forks](evidence/persist.json.gz). On the 8,596 traceable check
decisions, increase the scope of the *same learned rule*. The first three
rows use privileged knowledge of the original producer and could not
be deployed as written. Median edits are per search, including zeros.

| Where edits apply | Median writes edited | Of 624 predicted switches retained | New switches on 7,972 predicted unchanged |
|---|---:|---:|---:|
| First matching 48-bit key | 1 | 624 | 0 |
| Same complete three-input address | 18 | 492 | 243 |
| Same learned intermediate symbol | 95.5 | 407 | 537 |
| Every eligible write | 410 | 283 | 1,541 |

In 171 of the 624, deployment **never recomputed** the original key.
This may include a cache hit or a changed line; it needn't mean that
the position was never visited. Even among the other 453, only 204
retained the switch, with a median 129 edits before the first matching
computation. Another 79 retained the same switch without recomputing
that key at all. So reappearance is neither necessary nor sufficient.

On all 13,200 turns the 624 switches became 283 retained, 193 undone,
148 third moves. Add 1,541 unexpected changes plus 442 among opaque
turns. Total: **2,414**. Retained switches contributed +.023 pp on
the common denominator, all other changes −.077 pp. Of 98 large local
gains, 49 survived intact; of 87 large harms, 41 survived. This gives
a practical reason to train against **groups of uses of a computation**
rather than one occurrence conditioned on its having won.

## Macintosh transfer

[Build and parity](mac.py) · [incremental patch against X01](evidence/R02.patch)
· [guest results](evidence/guest.json.gz) · [match driver](games.py).
The ship-sized experiment uses two 64-byte tables. The corrected score
is cached at production; lazy and cached results retain the original fast
paths. C and 68000 agree on the perspective, packed borrow correction
and address, including when the board has no active search accumulator.
The target application resource fork grew 661 bytes to 143,815. The
819,200-byte disk has 13,312 bytes free. Full 2 MiB TT, 256 KiB evaluation
cache, observed 439,984 minimum free heap and 43,256 slack on the
57,344-byte stack. Host perft 11/11; 299/299 submissions matched the
corresponding host under JIT and 299/299 under the interpreter.

| Workload | X01 JIT ticks | Raw JIT ticks | Different moves |
|---|---:|---:|---:|
| Ordinary | 629,957 | 644,108 | 16 |
| Late | 839,945 | 840,548 | 10 |
| Second | 670,507 | 686,477 | 20 |

Equal aggregate counts per workload, different search trees. The observed
cost includes the changed mix of work; it does not isolate table overhead.
The lab disk is `heracles/build/recursive/R02/mac.dsk`, SHA-256
`541eb17bee612422f41efe71d931b5d0897266a56cd840c3382391a232b33019`.
Keep this as a research build. X01 is independent of these changes.

### Fixed timed screen · 512 fresh pairs

[Pre-play plan](check.md) · [public starts](evidence/openings.json.gz) ·
[configuration](evidence/timed-plan.json) · [run](evidence/timed-run.json)
· [turn ledger](evidence/timed.jsonl.gz) · [score](evidence/timed-result.json).

**R02 vs X01: 377 wins, 228 draws, 419 losses, 491/1,024 (47.95%;
paired 95% 45.38–50.52%).** 250/512 as White and 241/512 as Black.
Pair bins 76, 91, 205, 79, 61. Paired t interval converted to relative
Elo: **−14.3 [−32.2,+3.6]**. The interval includes zero. No flags,
illegals or caps. Both same-disk controls had identical decisions and
clocks under color reversal. Seven workers, 140.891 seconds for play.

Max Plus JIT .95. Ten free opening plies from TWIC 1631–1634, colors
reversed, fresh booted guests per side and leg, 3,609 initial ticks,
60 increment after a legal move within time. Independent dispatch to
mailbox-idle debit. No book, pondering, count cap or evaluation
adjudication. Claimable draws. The 400-additional-ply cap never applied.
All 133,185 turns re-refereed and reproduced by the respective host
engines using actual stopped flags or completed depths. The ledger
retains the stop modes, clocks, moves, counts, depths and scores.
These results apply to this screen, not to cyclic tournament play or
absolute ratings. No pooling with any earlier campaign.

**Decision.** Keep X01. The programs can be learned and shipped within
the disk envelope. This circuit did not earn a place. The experiment
does not isolate the cost of a changed search tree from the cost of
computing the program. Avoid adding more downstream expressiveness
until the objective predicts deployment better. With a fixed small
alphabet, change **one shared table cell for the entire search** at a
time. Include turns on which the winning leaf didn't use the cell.
Retain the seven-way loss vector, compare one-site to shared-cell
predictions on new families, then measure the interaction of two cells
before assuming additivity. R03's privileged scope controls explain
why this is worth testing; they are not themselves candidate policies.

## Reproduction and evidence map

**Read-only.** From this directory run `python3 -B verify.py` (standard
library). Add `--games` using `/home/corban/chessmaster/.venv/bin/python`
for python-chess and SciPy. The independent reader checks hashes, all
held-out raw table decisions, signed provenance, switch counts, control
comparisons, prices, corrected secondary review, cluster intervals and
the persistence results. Game mode checks legal histories, outcomes,
clocks and paired scores. It does not need the emulator, model providers,
original match or ROM. The hash inventory is an integrity aid, not a
trusted timestamp.

**Laboratory.** This directory lives in the shared research checkout.
Use the pinned source copy from the built X01 disk, not engine sources
from this checkout. `EXACT_ROOT` defaults to `/home/corban/heracles-exact`;
`RECURSIVE_WORK` to `heracles/build/recursive` here. Use Python with
assertions enabled, `-B` and `OPENBLAS_NUM_THREADS=1`. See `lab.py`
for hashes and `exact32` in the exact worktree for the X01 prerequisites.
Jobs create new records exclusively. Use separate copies and fresh scratch
locations for regeneration. Keep the archived model outputs: replaying
those requests would be a new experiment. Host clocks on the API records
are UTC from the local client, distinct from the session date.

| Stage | Commands / files under `heracles/recursive` |
|---|---|
| Collect | `trace.py fit tune`, `price.py fit tune`, `signals.py` |
| Independent starts | `panel.py`, inputs `https://theweekinchess.com/zips/twic{1631..1634}g.zip` in scratch `inputs/`; the lab and approximation public exclusion chain are required |
| Writers | `propose.py authors`, `reissue.py authors S-general S-latent L-general` for the recorded transport failures only |
| Train / route | `fit.py`, `propose.py routes`; archived requests, hashes and responses under `evidence/{authors,authors-reissue,routes}` |
| Tune / check | `replay.py all tune`, then `trace.py check`, `price.py check`, `replay.py all check`, `analyze.py fit tune`, `analyze.py review check`, `review.py` |
| Follow-ups | `witness.py`, `persist.py run analyze` |
| Hardware | `mac.py build verify`, `games.py 7 run audit` (worker count configurable) |
| Annotated games | `export.py ../build/recursive/R02-X01-60+1.pgn` (new path; round-trip moves, headers and result) |

R01 rows in `evidence/{fit,tune,check}.json.gz` begin with
`[pair,leg,ply,prefix,base,deep,number_of_writes]`. Prefix includes
the ten free plies. Each result is `[move,score,depth,counts]`. Traced
rows continue with `[site,fen,phase,material,q_hex,responses]`; optional
`[control_site,minus48,plus48]`. Site is `[signed_id,count,iteration,
ply,kind,alpha,beta,score,side,hash,hash_hi]` (kind 0 stand pat, 1 AB,
2 ply limit). Scores of edits are in **producer** perspective; the root
sign may be opposite. Response order is −48,−16,−4,0,+4,+16,+48.
`*-price` and `*-more` store child `[cp,expectation,depth,nodes,tag]`
by full UCI history including the child move; subtract child utility
from one. `*-all` starts each row with a parity-checked baseline then
one result per distinct arm in file order. Model tables store indices,
not cp. `R02.patch` against X01 expands the outer table to signed cp
and folds the ×8 stride into intermediate symbols.

The 13 model requests (3 errors) took 39.949 summed seconds and 26,785
serialized input bytes. Only Gemini returned nonzero reported cost
($0.0001492 total); missing billing fields are unknown. Fit took 8.654 s
including feature reconstruction and four-fold evaluation of 373
distinct shapes. There were 36,231 d10 child grades across the three
splits and 20,800 d8 static grades, plus Patricia, replays and illustrative
witness checks. A separate standalone one-position `judge.rate` smoke
test returned an answer but left the UCI event loop alive on shutdown;
the process was closed and the result wasn't used. Bulk runs use process
pools. `games.py` explicitly reads the exact-worktree scoring module
because the lab contains a different `score.py`.
