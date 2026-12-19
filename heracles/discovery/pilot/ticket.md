# D13 · One extra look, charged to this turn

After D12b failed both thresholds. Development **mining**, not selection
or a clock result. Follow [the root design](../../../research_notes/Superoptimizing%20Heracles%20for%20tournament%20play/unconventional.md#L74-L78).
Use a new issue of [TWIC, 1610](https://theweekinchess.com/zips/twic1610g.zip)
`b7c783988f6158fbe398d21b60b4a9e662c8f3366d513b5d5011c650a1d754b8`.
Shuffle games with seed 321230; first 400 usable distinct families. Use
the architecture symmetry key for exclusion at 8 and 10 plies and at the
root; exclude these keys from the old **train/dev** pools as well. Require
at least 26 plies. Choose one uniformly among eligible plies 12 through
the penultimate position (two or more moves, no claim or terminal, legal
history); keep positions in check. No outcome, teacher or engine filter.
Keep the 6-ply cluster for uncertainty. No release lists for exclusions;
any future confirmation needs an independent overlap screen.

* SprintAD host. At odd zero-based rows rebuild a shared 10,240-count warm
  search two plies earlier; even cold. Charge 102,400 counts total for
  each decision, no free verification or extra iteration. Same replay
  limits across schedules, including displaced work and actual fallback.
  Require observing stock to match an independent unmodified probe through
  every completed iteration and submission. Reconstruct each intervention
  from the legal prefix. Check identical events through nomination, zero
  difference on no-fire and at most one action. No accounting for Mac
  branch/clock overhead yet. Charge all host work including repeats.
* At each completed iteration merge all root retries by full HMove. A
  completed unreduced call (including any re-search), a checking move,
  tactical, mate score or absence breaks the run. Otherwise require every
  attempt a completed reduced fail-low. Keep the last reduction per depth
  and sum these within the uninterrupted run. First nonmate completed
  iteration ≥6 with any run ≥2: longest, then largest sum, then first in
  original legal order. Freeze z (LSB first): winner changed since last
  depth, any fail-low retry, last reduction ≥2, last return within 24 of
  its alpha. No new nomination. Root in check cannot qualify.
* One unreduced scout the next iteration only, when that move first would
  actually be reduced. Retire even across retries. Preserve all usual
  verification, ordering and termination. Controls at the same total count:
  keep stock, instead give the scout to a uniformly drawn **other** eligible
  quiet (same one if sole, seeded by row), or instead try the nominee
  second on the first root pass of the next iteration only (if first leave
  it there; suppress its later duplicate). These controls are equal-budget,
  not identical costs per scout. Price event counts and actual subtree work.
* Grade all changed children symmetrically, with legal histories, fresh
  single-thread SF d15, 8 MiB, opponent WDL. Log calls separately from
  architecture trials. Up to 2,400 distinct primary labels. Audit 50 largest
  absolute ticket swings and 50 randomly sampled remaining ticket changes
  (or all if fewer) with SF d19 and Demolito d14, up to 400 labels. No
  candidate-only relabels. Preserve bounds/errors; no estimates with
  incomplete primary pairs. Include unchanged and ineligible rows at zero.
  Report signed mover difference in percentage points, harms and rescues
  ≥10, 6-ply cluster bootstrap, and results inside/outside plies 40–120.
* `V*` = sum positive ticket improvements / 400. `V(z)` = sum of positive
  **cell totals** / 400. `Vconstant` = max(0, mean). Park this ticket if
  `V* < 0.25`, park the selector if `V(z) − Vconstant < 0.10`. If either
  survives, inspect concentration, second judges, near ties and exact
  overlap before fitting any selector on separate families. These floors
  price more research, not a playing decision or Elo. No search change,
  games or claim about the proxy from this pilot.
