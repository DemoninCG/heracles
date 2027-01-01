# Which judgments change the move?

Stage 3 · First investigation · 27 December 2026

**Black to move.** Compare `35...Nf6` and `35...Nxf2` in archived turn 461.

```text
5rk1/5rpp/Q2R4/1p1p1q2/1PpPpNn1/4P1P1/5P1P/2R3K1 b - - 15 35
```

In a small game I can solve completely, one change among 73,431 static score occurrences recovers the move preferred by all four deeper engines. **The change rewards a bad continuation.** Correcting just that mistake sends the player back to the worse move.

This matters for distillation. We can train a cheap player to choose a move for reasons that will fail it on the very next turn. The study separates three questions: which continuations the player considers, which scores decide the move on those continuations, and whether the player can actually follow through.

[Original plan](plan.md) · [Referee design](referees.md) · [Selection rule and proof](selection.md) · [Follow-up on the next turn](answers.md) · [Data and reproduction](reproduce.md)

## What happened on turn 461?

H is the ordinary 3.6 static evaluator; S is Stockfish 19's static evaluator on the reviewer's scale. Give Black a proposed move, let White choose **any** legal defense, and let Black choose **any** legal answer. Resolve captures, promotions and checks as specified below. In this table positive scores favor Black.

| Proposed move | H value | S value | Stockfish 600k grade for Black from the earlier review |
|---|---:|---:|---:|
| `35...Nf6` | −6 | +27 | 0.75% |
| `35...Nxf2` | −96 | +32 | 50.00% |

The critical line is `35...Nxf2 36.Kxf2 Qh3`. H scores the position at −99; S gives it +32. Use S at that one stop and H everywhere else. The score for `...Nxf2` rises to +32. Even if **every other** stop independently uses either evaluator, this one replacement guarantees that `...Nxf2` beats `...Nf6` in the small game.

Now look at **`37.Kg1!`**. The quiet king escape was outside the tactical continuation. Reckless at depth 14 preferred `36...g5` to `36...Qh3`; Patricia and Viridithas independently preferred it by 152 and 824 of their respective centipawns. At depth 16 all four engines preferred `...Nxf2` to `...Nf6` in the original position and evaluated the position after `...Qh3` against Black.

Merely adding the king escape at the same stopping depth cannot repair the line: Black has `37...Rxf4`, worth +219 on S's immediate score before White can recapture. Give Black all replies to `37.Kg1` and resolve tactics again. Now even Black's best reply, `37...Rxf4 38.exf4`, leaves −236. Restore this one missing option to White on the S tree. Black's value for the sacrifice falls to **−14**; `...Nf6` still has +27. The better answer `36...g5` was in the original game, evaluated at −23. Giving it the same longer examination raises it to +23. Even that falls short of the old +27 on the other branch.

This is a constructed intervention on an observed position. The move choices in a live 160,000-count search can have entirely different causes. [The independent replay](check.py) checks the scores, legal branches, replacement and counterfactual.

## 1. Does evaluation help on identical continuations?

I used the [reviewer's 600 screened turns](../evaluation/README.md#reconsidering-the-initial-hypothesis) from 433 openings. Each comparison offers two plausible moves already proposed during play analysis. The primary comparison uses Heracles at 160k counts and the Stockfish-evaluated hybrid at 160k. They differ 271 times. A control uses ordinary Heracles at 160k and 1.28M counts, differing 161 times. This removes Stockfish from *both* proposal roles in the control. The samples overlap. The initial screen and historical grades still involve Stockfish.

For each of the **684 distinct proposals on 309 disputed turns**, restore the game history and build the small game above. Beginning after the third ply, allow a static stop outside check and all legal captures and promotions for two further plies. Require every legal evasion whenever in check, including at the horizon. Handle mate, stalemate, the shared ending rules and Heracles' draw conventions. In particular Heracles scores a repetition on its second occurrence; six proposals ended immediately on that convention and one on insufficient material. Full enumeration produced **10,438,371** replaceable static occurrences. Transpositions reached on different paths count separately.

Two independent pilots start after each forced proposal with clear tables and 16,384 counts apiece, using Simple with H or S. Retain the three legal moves attracting the most work at each of the first two decisions, including re-searches. Use the same move-code order for ties and unvisited slots. Only 4 of 2,019 reply slots needed zero-work fillers for each pilot; 180/6,020 H and 168/6,024 S answer slots did. Evaluate those lists, their union, or the full game with each judge. The lists come from actual searches. The returned values come from solving the resulting finite games afresh, with no reused speculative bounds.

**Results.** Estimated change in the earlier 600,000-node Stockfish grade, percentage points per original turn. The reference is choosing ordinary Heracles' 160k proposal every time. Tied predictions split credit, agreements contribute zero. Approximate 95% intervals use paired differences clustered by opening.

| Lists used for both sides | H judge, primary | S judge, primary | H judge, control | S judge, control |
|---|---:|---:|---:|---:|
| H pilot | +0.263 | +0.653 | +0.198 | +0.453 |
| S pilot | +0.433 | +0.756 | +0.174 | +0.492 |
| Union | +0.232 | +0.704 | +0.156 | +0.427 |
| Every legal reply and answer | +0.260 | +0.714 | +0.194 | +0.440 |

| Paired contrast | Primary | Heracles-only proposals |
|---|---:|---:|
| Switch judge on complete game | **+0.454 [+0.082, +0.827]** | +0.246 [+0.0002, +0.492] |
| Switch judge on union | +0.472 [+0.091, +0.853] | +0.271 [+0.012, +0.531] |
| Switch judge, averaged over H and S lists | +0.357 [+0.016, +0.697] | +0.287 [+0.061, +0.512] |
| Switch lists, averaged over H and S judges | +0.137 [−0.043, +0.316] | +0.008 [−0.116, +0.133] |
| Judge effect minus list effect | +0.220 [−0.150, +0.590] | +0.278 [+0.061, +0.495] |
| Interaction | −0.067 [−0.471, +0.337] | +0.063 [−0.188, +0.314] |

The complete-game result supports improving judgment on comparable continuations. It leaves open the relative size of the two effects in the primary comparison. Removing the two extra tactical plies, still resolving checks, gave +0.433 on the primary comparison. The change from adding them was +0.021 [−0.451, +0.493]. This does not establish equivalence between horizons.

**Why a shortlist can look better than full enumeration.** For a fixed judge and proposal, with legal defenses `D`, answers `A(d)` and tactical returns `q`, the value is `min_d max_a q(d,a)`. Omitting defenses can only raise it; omitting answers can only lower it. Restricting both can conceal large errors. On H values, the H list of defenses alone inflated 159 proposal scores and the H list of answers alone depressed 390. With both lists restricted, 342 of 684 scores matched the full value. On S values the corresponding S counts were 100, 340 and 438. Each pilot tended to cover the continuations its own evaluator found important. The full value is exact for the stated small game; additional plausible yet badly scored lines can move it further from the deeper grade.

## 2. How much comes from Stockfish grading itself?

I had Patricia 5.1, Reckless 0.9.0 and Viridithas 20 independently search each proposed child to depth 12, restoring history. Each votes only on differences of at least 20 cp *within its own scale*. Two votes in the same direction decide a pair. Of the 271 primary disagreements, **49 favored the hybrid, 22 favored ordinary Heracles, 200 were unresolved**. Of the 71 decided, Stockfish's historical grade agreed with 60, opposed seven and tied four.

Switching H to S on identical complete continuations gained **1.92 [0.04, 3.80] net panel-preferred choices per 100 original turns**, including ties at half weight. This is an ordinal measure. With no minimum margin the gain was +2.50 [−0.79, +5.79]; at 50 cp it was +0.83 [−0.14, +1.81]. On the Heracles-only control the 20 cp result was +1.08 [−0.37, +2.53]. Direction is more stable than precision. These programs can share ideas, data and blind spots. Neither grade measures game strength.

**Which labels?** I compared teachers with Reckless and Viridithas as held-out referees. Each referee must see a 20 cp difference. Average their votes within a turn, giving half credit for a tied prediction. When testing a three-engine vote, leave the referee out of that vote. The following percentages concern the 154 primary and 116 control pairs decided by at least one of the two. They are conditional on those samples.

| Source of pair ranking | Primary | Heracles-only |
|---|---:|---:|
| Patricia depth 4 | 50.97% | 50.43% |
| Patricia depth 8 | 62.66% | 64.22% |
| Stockfish depth 8 | **69.48%** | **74.14%** |
| Approximate older 50/50 Stockfish 8 + Patricia 4 | 62.01% | 63.79% |
| Phase-dependent split-label rule from 3.6 | 67.53% | 74.14% |
| 50/50 with Patricia also at depth 8, exploratory | 66.56% | 70.69% |
| Three depth-8 votes, holding out each referee | 68.02% | 73.49% |
| Stockfish depth 12 | 70.45% | 75.00% |

For the blends I fit a quantile map on other openings, then averaged logistic scores. The phase rule uses the mapped Stockfish score alone from phase 7 up. These approximate the [historical score labels](../../heracles/review/measurement/v35/speed/net/split_labels.py), with a different sample, no outcome term and no student training. The older blend trailed Stockfish 8 by 7.47 points [0.06, 14.88] on primary pairs. With both teachers at depth 8 the gap narrowed to 2.92 [−2.94, 8.79]. The three-engine result was also unresolved against Stockfish 8. Offline computation differed across rows.

**My decision:** keep Stockfish 8 as a strong, cheap reference; keep the phase rule as a training control. Use other engines to challenge consequential choices. Preserve their disagreement and spend extra grading effort on those positions. The panel here selected between supplied moves. It could miss a winning third move entirely. A trial of broader candidate generation should allow each engine to nominate a move, then give every distinct proposal equal independent scrutiny. A label that wins this screen still has to improve a matched student in play.

## 3. How many corrections suffice?

The complete game had **98 strict reversals** on the primary pairs. The original grade favored S's choice in 56, H's in 24 and tied 18. For each reversal set an integer threshold `t` at the upper midpoint of S's two scores. Require S's preferred proposal to reach `t` and its rival to stay below `t`.

At a single score occurrence, in **repair** mode it costs zero if H satisfies the requirement, one if only S does, and infinity if neither can. For **robust** mode, the free choice must succeed under either score; it costs one to require S if only S works and infinity if S fails. Fixed terminal values have no paid option.

At a maximizing node `value ≥ t` requires one successful child; at a minimizing node it requires all children. Reverse those rules for `value < t`. Take the minimum cost for one and the sum for all. This is exact by induction: child occurrences are disjoint, so witnesses for different required children combine and each required child needs its own witness. In robust mode, if no child at an OR is guaranteed, their separate failing assignments can be combined. This reasoning would change for decisions coupled across transpositions.

| Per reversal | Min | Median | Max |
|---|---:|---:|---:|
| Static occurrences, both proposals | 73 | 25,254.5 | 165,458 |
| Minimum repairs, other scores stay H | 1 | **4** | 28 |
| Minimum robust replacements, others independently H or S | 1 | **5** | 28 |

These are minima **for that cut**, chosen with hindsight. A different cut can require fewer. In 61/98 cases both requirements cost the same. For comparison, independently substituting S with probability `repair count / occurrence count` achieved both inequalities with a mean probability of only **0.0143%**. I computed this by multiplying probabilities for AND and multiplying complements for OR. This is a stricter target than getting the move right. No time saving follows without a way to locate the corrections.

**Why the distinction matters.** Suppose a move has `n` continuations under our control. H gives all of them zero. S gives one of them 1 and all the others zero. An alternative is worth ½. One replacement is sufficient even in robust mode. If the exceptional index is uniformly random and all the cheap observations are identical, even an adaptive rule with `k` distinct queries can find it with probability only `k/n`: until the first success every observed result is the same. There can be an arbitrarily large gap between the length of a sufficient explanation and the effort of discovering it.

## 4. Can H locate useful corrections by itself?

For each possible stopping point, walk its path. Let `h` be its score, `L` the largest value of any sibling at a maximizing ancestor, `U` the smallest at a minimizing ancestor. Use H values only. Under independent bounded score changes, the smallest uniform error allowance that lets this path become optimal, allowing ties, is

```text
ε = (max(h,L) − min(h,U)) / 2.
```

The [proof and assumptions](selection.md) explain why both sides of the path matter. I tried purchasing S scores first at small `ε`. The two controls select by distance to the H proposal score or at random. Each gets the same maximum number of calls **per proposal**. Rank on H once, replace and back up, average choices over 16 paired tie breaks. This is a diagnostic with an already materialized tree. The teacher was computed everywhere offline for auditing; the ranking sees none of its values.

In turn 461 H's best line after `...Nxf2` ended at `...Qg4` (−96). The decisive stop at `...Qh3` (−99) ranked **second** by this rule among the stops following `...Nxf2`, with radius 1.5 cp. Four purchases per proposal found the sacrifice in every shuffle. This also illustrates why an influential score can be a bad training label.

| Calls | Strict reversals copied: random / distance / ε | Strict agreements disrupted by ε | Change in Stockfish grade from ε | Change in panel choices per 100 |
|---|---:|---:|---:|---:|
| 1 | 0.16% / 2.68% / 31.70% | 12.00% | +0.109 [−0.096, +0.314] | −0.42 [−1.78, +0.94] |
| 4 | 0.48% / 10.91% / **40.94%** | 18.25% | +0.419 [+0.103, +0.734] | +0.53 [−1.10, +2.16] |
| 16 | 1.47% / 22.26% / 56.82% | 16.25% | +0.366 [+0.006, +0.725] | +0.08 [−1.75, +1.90] |
| 64 | 6.15% / 36.19% / 71.30% | 16.78% | +0.423 [+0.047, +0.798] | +0.52 [−1.22, +2.26] |

The copying and disruption rates use the 98 strict reversals and 125 strict agreements respectively, giving half credit for ties. The remaining 48 pairs include tied scores. The grade columns use all 600 turns against pure H on the full small game. At four calls on the Heracles-only control the changes were +0.223 [−0.038, +0.484] and −0.57 [−1.93, +0.78].

**The signal is concentrated and fragile.** Dropping the five largest absolute four-call contributions after looking reduces the primary Stockfish gain from +0.419 to +0.118. A sign-only Stockfish vote gives +1.39 [−1.06, +3.83] net choices per 100 turns. The independent panel also sees no clear gain. Partial substitution can even pick a move rejected by both pure judges: in turn 1302, H prefers `55.Ng3` over `55.Ng7` by 23 to 6, and S by 32 to 17. The four-call mixture gives 12 to 13 in every shuffle. No single budget is confirmed. The evidence is strongest for locating influential scores, weaker for **improving** them.

## 5. Can we play the continuation?

I reopened the position after each finite-game winner and its selected worst defense, for all 98 strict reversals. [Reckless proposed an alternative answer; Patricia and Viridithas judged both](answers.md) at depth 14. An objection counts only if both judges prefer the alternative by at least the stated margin.

| Whose line? | Has a third ply | Rival proposed | Objections at 20 / 50 / 100 cp |
|---|---:|---:|---:|
| H | 98 | 62 | 33 / 25 / 10 |
| S | 96 | 57 | 23 / 11 / 4 |
| S, restricted to its 56 better first moves by the historical grade | 56 | 35 | 18 / **8** / 2 |
| S, restricted to the 14 improvements worth at least 10 percentage points | 14 | 8 | 4 / **3** / 1 |

The two missing S answers ended in a repetition under Heracles' convention and insufficient material. The H and S lines differ. These counts challenge individual answers; they do not establish whether the selected defense is objectively strongest or whether the player would find an alternative when actually given another turn. Turn 461 motivated this analysis and remains included. Turn 443 is a useful failure in the opposite direction: the small S game prefers `46.Ra3`; the deeper grade favors `46.Kf1` by 36.7 percentage points. Precisely copying S's answer to a short question can hurt.

### A way to measure the cost of having to answer later

For one proposed move fix a common continuation standard `q(d,a)` for defense `d` and our answer `a`. Let `B(d) = max_a q(d,a)` and `V = min_d B(d)`. Suppose our future player can attain only `P(d)`, for example the best answer on a stored list. Write `loss(d) = B(d) − P(d)` and `slack(d) = B(d) − V`. Then

```text
V − min_d P(d) = max_d [loss(d) − slack(d)].
```

Substituting the definitions gives the identity. A weak defense leaves slack: we can afford to mishandle it by that much. A defense that was harmless with unlimited choice can become best against the actual player. To keep the original value within `δ` we need an attainable answer worth at least `V − δ` **after every defense**. We need not recover the best continuation on each branch.

For instance, two defenses allow best scores of 0.80 and 0.55. Losing 0.20 against the first leaves the guaranteed 0.55 intact. Losing 0.30 there makes that defense decisive, even with perfect play on the second. Costs matter most where a future inability to act exceeds the margin the defense gave us.

This changes what I would teach. Alongside the grade of the submitted move, test whether the student can find *some* adequate response after the opponent challenges it. A teacher can propose an expensive strategy that the student cannot execute. The student can also find a different, easier way to preserve the value. The equation holds for a fixed worst-case opponent and a common value scale; it does not make the referee scores exact.

### How much of the apparent deficit is a measurement artifact?

I tested the identity's practical premise by binding the player to its pilot's three answers but allowing the opponent **every** defense. In 133 of 684 proposals, S lost at least 50 cp of its own finite-game value. In 88 of those the loss had been hidden: with the opponent also restricted, the value had been within 10 cp of the full score.

The catch is that the pilot spent little or no work on answers to many unappealing defenses. The experiment's fallback ordering then mattered. Across 19,063 defenses, S's shortlist contained no searched answer 2,186 times and only a partially searched set another 11,544 times. I gave S *all* answers wherever its shortlist had no searched answer. The 133 large deficits fell to 28. Giving it all answers whenever even one slot needed filling reduced that to 21. For H under its own scores, the equivalent counts were 151 → 48 → 45. This follow-up is deliberately generous, giving away work for free. The original deficit cannot be read as the failure rate of a player allowed to think after a surprise.

## Research decision

The case for stronger judgment survives holding the continuations fixed. The case for a particular replacement network remains open. The path calculation can find leverage using H alone, but it presupposes a complete H tree. It can also turn a wrong explanation into the right first move. These facts make a small next test more useful than a large new training run.

**Next discriminating test:** on fresh turns selected without Stockfish screening, log what the live selective player knows about a score while unwinding a search. A cutoff may supply only an inequality for a sibling; propagate intervals for the path radius and keep the ordering unknown where those intervals overlap. Compare against just rechecking the current best line and the closest rival. For matched allowances, grade the submitted move and a response to an independently selected defense. Include a branch where the player sees the defense first and gets the time it saved. If incomplete bounds erase most of the concentration, or a cheap control matches it, the full-tree result has little engineering value. If it survives, that identifies a specific job for an inexpensive second evaluator.

All work here was offline. The [final ROM-only floppy](../boot/README.md#current-research-baseline) is the new packing baseline. This study used neither its free space nor the Mac's clock. No trained student, strength gain, FIDE conversion or universal lower bound follows from these measurements.
