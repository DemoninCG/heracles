# What did the extra thinking buy?

White to play on move 9, with 432,000 ticks left on each clock. In the [3.6 versus 3.3 release match](../../heracles/review/measurement/v35/speed/final33/plan.md), opening **line 4**, both games began `9.axb4 Bxb4 10.O-O`.

```text
rn2kbnr/1bqp1ppp/p3p3/8/1p1NPP2/P1N5/1PP1B1PP/R1BQK2R w KQkq - 0 9
```

| White | 9.axb4 | 10.O-O | Both White moves |
|---|---:|---:|---:|
| 3.6 | 25,405 ticks | 9,463 | 34,868 |
| 3.3 | 8,438 ticks | 25,671 | 34,109 |

White's cumulative time difference went from **282.78 seconds to 12.65 seconds** in a single turn. Both reported depth 13 on move 9, after 297,792 counts for 3.6 and 70,047 for 3.3. The hard stop caught 3.6 on move 9 and 3.3 on move 10. Did 3.6 effectively do some of move 10's thinking on move 9? Could it have safely deferred the work until it saw the recapture? Would some *other* Black reply have punished an early decision?

One tempting explanation is that the long first search anticipated castling. Another is that a difficult alternative consumed time on move 9, and the short second search arose independently. These two records cannot distinguish them. The programs, clocks and private state all differ. Even the move 3.6 would have submitted at 8,438 ticks is unknown.

## How unusual was this?

These are descriptive counts from the [published log](../../heracles/review/measurement/v35/speed/final33/evidence/clock.jsonl.gz). In each pair, compare **White with White** on the same opening. A tick is 1/60 second under this protocol.

- Of 1,200 pairs, 719 agreed on White's first move. In 410 of those the absolute time difference was at least a minute; in 118 it was at least three minutes.
- In 259 pairs both sides played the same first three plies. Among those, 46 had a White time difference of at least three minutes on move 9. Only **two** of those 46 were within 30 seconds cumulatively after White's next move. Line 4 is deliberately unusual.
- Across 3.6's 156,635 turns, 16,984 hit the hard stop (10.8%). These turns accounted for 353,826,639 of 1,683,720,050 debited ticks (21.0%). That is the whole cost of those turns. The log does not identify a recoverable fraction.
- 3.6 averaged **726.21 counts per search second** as White on move 9, **901.56** across all turns (total counts divided by total search time). Move 9 mixes opening material, cold state and a particular allocation of time. This comparison isolates none of them.

The clock initially covers 32 remaining moves to the first credit because eight moves have been imposed. Later credits cover 40. A nominal 180 seconds × 890.17 suite counts/second gives a useful scale, with no fixed allotment of 160,000 counts to any position.

[Recount](check.py) · [turn fields](../../heracles/review/measurement/v35/speed/final33/match33.py#L115-L148) · [clock audit](../../heracles/review/measurement/v34/clock_audit.py#L7-L57) · [search stopping and partial submissions](../../heracles/engine/search.c#L2265-L2336)

## A comparison that could separate the explanations

**Proposed, unrun.** Use one player, initially 3.6, from an identical history. Compare stopping early (S) and continuing (L). Record the move the player would actually submit at each stop, including any salvage from a partial iteration. For the example, take the observed 3.3 debit only as an early budget to try; measure the actual 3.6 debit at delivery.

If the two submissions differ, the extra computation affected the present choice. If they agree, keep the public game history intact and compare continuations after the same legal reply. Let `V(i,j)` be the expected final game score with **retained state from i** and **the clock after paying for j**. State includes ordering history, scores used to allocate time and both caches. Use the same continuation player throughout.

| | Pay for S | Pay for L |
|---|---|---|
| Retain S | `V(S,S)` actual early stop | `V(S,L)` charge the extra time, discard its work |
| Retain L | `V(L,S)` give the extra work for free | `V(L,L)` actual late stop |

The diagonal gives the two stopping choices for this one player. The other cells are diagnostic interventions.

```text
Net effect = V(L,L) − V(S,S)
           = [V(L,L) − V(S,L)]  value of the extra retained work at the shorter remaining clock
           + [V(S,L) − V(S,S)]  effect of paying for it with the earlier state
```

If the first term is positive mainly following anticipated replies, the work may be preparing specific continuations. If it persists after unexpected replies, look for more general learning. If it vanishes but the next search gets shorter, test where the saved time went over the rest of the game. A negative term is possible: stale evidence can mislead. Comparing the same state effect at the other clock shows whether its value depends on time pressure.

The observed `...Bxb4` gives one conditional question. Test other credible defenses separately. To judge a stopping policy, include **all** eligible turns, including those where the later move differs, and allow the opponent to choose freely. Selecting only cases of agreement after looking ahead would hide the reason it can be worth checking a move we eventually play.

This builds on the [earlier discussion of handoffs](../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#L653) and [state swaps](../../docs/AGENT_DISCUSSION_3_2.md#L166-L176). Neither a comparison between different engines' caches nor a sum of teacher scores on successive boards supplies these four quantities.

## Which historical reversals need explaining?

The following are competing explanations and ways to distinguish them. None of the historical effects should be assumed to transfer unchanged to 3.6.

### 1. When is one bit enough?

[D48–49](../../heracles/discovery/README.md#L1898-L1979) found five callers of an exchange test that needed a yes/no result. The exact rewrite saved 4.12% on the ordinary suite. Yet in [Q3](../../heracles/review/measurement/v34/README.md#L316-L340), clipping **only confirmed high scores** to the cutoff changed 201 of 640 warm submissions. Suppressing cache writes alone changed two; suppressing them once the return was clipped changed 201 relative to clipping with the writes kept.

**Distinction:** a cutoff can be correct while its margin still influences later decisions. A changed return can also redirect work by changing what the cache will supply next. Hold the immediate decision fixed and vary the returned magnitude and the later availability of the exact result independently. The old experiment already establishes interaction. The open question is which differences buy game points after charging for preserving them. Counting wrong cutoffs misses this distinction entirely.

### 2. Can a more accurate evaluator make the wrong decisions more likely?

In [N1](../../heracles/review/measurement/v34/README.md#L399-L442) a refresh reduced warm label error by 21% and lost 54.74 self-play Elo to its matched older-data control at 16,384 counts. The mean bonus for the side to move rose from 35.69 to 62.32 cp on held-out search positions. Later, a [tempo adjustment on a different network](../../docs/TRIED_IDEAS.md#L931-L941) gained 46.42 Elo at 98,304 counts.

Consider a complete fixed tree with every leaf at depth `d`, no terminal exceptions, and mover-relative scores. Adding the same `δ` to each leaf shifts the root by `(-1)^d δ` and preserves every choice. In Heracles the leaves can have different parity, and an absolute score can decide whether a continuation is investigated at all.

**Discriminator:** does matching the mover bonus restore play while preserving the improved predictions? Measure separately the ranking on identical alternatives and which alternatives the live player ever considers. Persistent losses with matched calibration would favor a different explanation, such as larger errors precisely on the consequential alternatives. The two historical studies alone cannot establish a common cause.

### 3. Why can extra depth lose, and expensive verification start winning?

[A08](../../docs/ARCHIVED_BRANCHES.md#L19-L25) gained 0.88 nominal plies in verification and then scored 41.41% against 3.2 at 40/2. [Restoring one ply locally](../../docs/AGENT_DISCUSSION_3_2.md#L166-L176) changed 29 of 128 subsequent submissions, 15 even when the examined return and source move agreed. Separately, the [F2 extension bundle](../../heracles/review/measurement/method/F2/F1F2-ladder.json#L260-L265) averaged −8.94 ± 2.52 Elo at 16k and +10.83 ± 2.80 at 98k (one standard error; [factorial design](../../heracles/review/measurement/method/F2/plan.md)). It included multicut and negative extensions.

**Discriminator:** does extra work reveal a defense that was missing, or does it mainly change which later branches inherit good evidence? Compare the effect of supplying the missing defense alone with that of carrying the revised history alone. At small budgets the verification itself may crowd out the alternatives it is meant to distinguish. Compare the same opening families across budgets, separating the frequency of opportunities from the consequence per opportunity. A short-budget rejection is particularly weak evidence about the long-budget sign here.

### 4. Which surprises need no new theory of chess?

- **Cost on the target.** The [pawn–king residual](../../docs/TRIED_IDEAS.md#L1033-L1050) gained about 17 Elo in pooled fixed-work pilots. The port lost 14.47% throughput. Its estimated time penalty exceeded the pilot gain; a negative clocked match was never established by that estimate.
- **Choice of comparison.** In [R7–8](../../heracles/review/measurement/v35/speed/relaxed/plan-R8.md#L44-L57), comparing positive and negative perturbations could miss a loss common to both directions. The chosen piece values together lost 28.9 Elo against the incumbent setting.
- **Selection and interaction.** In [R9](../../heracles/review/measurement/v35/speed/relaxed/plan-R9.md#L33-L50), the two promising effects summed to roughly +9. The actual combination scored −2.78 ± 3.00 in confirmation. Selection noise and changed surroundings both remain plausible.

## How large could an opportunity be?

Couple two games on the same start, opponent and randomness. Suppose an intervention leaves the move, clock, retained state and all externally visible behavior identical until an event `E` first occurs. Let `R` be the control's eventual game points. Then the largest possible average gain is bounded by

```text
E[1{E occurs in the control game} × (1 − R)].
```

The games coincide up to the first opportunity. Outside it the gain is zero; inside it the best final score is one. Count a game once even if the opportunity recurs. For scale, +50 **self-play** Elo from an even matchup requires about 7.15 extra points per 100 games. A perfectly free intervention confined to five games per hundred cannot do it.

This bound needs a representative control and a genuine first opportunity. A test paid on every turn can change the clock before it ever fires. A new architecture can change which positions arise. The lopsided 3.6–3.3 match above is useful for observing time, unsuitable for putting a ceiling on gains against 3.6.

## Questions to take to the literature

1. When is it cheaper to establish that a satisfactory continuation will be **findable later** than to find it now against every defense? What assumptions about the adversary and future budget are required?
2. How can the cost of **discovering** a useful distinction be bounded separately from the size of its answer? What survives when several moves are acceptable?
3. Which conclusions still hold when acquiring evidence changes what will be examined next, the cost of later choices, and the positions the player will face?

The most useful result from another field would make a different prediction on one of these comparisons. A result that assumes free access to the decisive fact, independent alternatives, or a fixed set of evaluated positions needs its assumptions checked here first.
