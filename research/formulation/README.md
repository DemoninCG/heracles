# What must the Plus know before it moves?

Independent problem formulation · 26 December 2026 · Before the literature review · [Research plan and rationale](../methodology.md)

White to move, with a king on **a6** and a pawn on **a3**. Black has only a king, on **c3**, **d5** or **e8**. All three positions are wins. White has the same six legal moves in each.

1. If you were told which **two** of the three positions you might be playing, could you always name one move that wins in both?
2. Could you do it for all three?
3. How do the answers change if you have to name White's next **two** moves in advance? What if you can look at Black's reply before naming the second?

```text
8/8/K7/8/8/P1k5/8/8 w - - 0 1
8/8/K7/3k4/8/P7/8/8 w - - 0 1
4k3/8/K7/8/8/P7/8/8 w - - 0 1
```

Of course the Plus can see the black king. The restriction models a computation that has so far treated those positions alike. We can ask exactly when it would have to make a distinction.

## What the chess requires

The [shipped king-and-pawn bitbase](../../heracles/engine/kpk_data.h) gives the following answers. Each non-winning choice draws against best defense.

| Black king | Winning White moves |
|---|---|
| c3 | Kb5, a4 |
| d5 | Kb5, Kb6 |
| e8 | Kb6, a4, Ka7, Kb7 |

**Every pair can share a move. The three together cannot.** Checking each pair for a conflict would miss the need to distinguish at least one case. Picking one best move as the training label could make the opposite mistake: treating two positions as requiring different answers when one move would serve both. Perfect knowledge of the three starting values alone also leaves the choice unresolved.

Consider the uniquely shared first move of each pair. For each starting position separately, which *single* second move preserves the win against **every** legal reply to that first move?

| Black kings | First move | Second move for the first position | Second move for the second position |
|---|---|---|---|
| c3 / d5 | Kb5 | a4 | Kb6 |
| c3 / e8 | a4 | a5 | Kb7 |
| d5 / e8 | Kb6 | a4 | Kb7 |

Now **no pair can share a fixed two-move sequence**. For example, after `1.Kb5 Kb3` only `2.a4` wins; after `1.Kb5 Kd6` only `2.Kb6` wins. Both candidate second moves are legal in both cases.

Yet these two questions, asked on successive turns, preserve the win in all three starts:

1. Is the black king on rank eight? Play **Kb7** if so, **Kb5** otherwise.
2. After Black replies, is the black king on rank six? Play **Kb6** if so, **a4** otherwise.

White can forget which of c3 and d5 it faced. The reply makes a sufficient distinction available when it matters. The rule covers all 16 reply paths after the selected first moves. It says nothing about White's later technique.

**Sometimes the distinction cannot wait.** Put White's king on h5, its pawn on c4, and Black's king on g7 or h7. Both positions win with the same four legal moves. The one-square displacement reverses the decision:

| Black king | Only winning first move | What goes wrong with the other choice? | White's next task |
|---|---|---|---|
| g7 | Kg5 | `1.c5? Kf6` draws. | After `1.Kg5 Kf8` only `2.Kf6` wins; after `1...Kf7` only `2.Kf5` wins. |
| h7 | c5 | `1.Kg5? Kg7` draws. | `2.c6` wins against every reply. |

These examples were selected to expose the difference. Heracles already knows these endings. Their value here is that the answers can be checked without trusting a stronger player's preferences.

## The question I want to carry into the review

> **Which facts must the player establish before committing to a move, which can it afford to discover after the opponent replies, and how cheaply can it tell the difference?**

There are two quite different costs in `1.Kb5`. One is finding `2.a4` or `2.Kb6` when needed. The other is establishing, *before* playing `1.Kb5`, that no reply will leave White without a continuation it can find in time. Knowing a short rule in hindsight gives us very little information about the second cost.

This is the point at which I would question a familiar assumption about difficulty. Imagine two winning moves. One allows twenty replies, all met by the same simple idea. The other allows two replies, one demanding a sequence of quiet only moves that the Plus will have to rediscover. Which is easier to choose safely? Which is easier to play out? The order can differ. A useful account of chess difficulty should explain both.

## A precise starting point

For a specified standard of play, let `Q(x,a)` be the value of move `a` in situation `x`, in game points to the mover. Define the acceptable moves

```text
Aε(x) = {legal a : max_b Q(x,b) − Q(x,a) ≤ ε}.
```

In the examples, the standard is optimal play in the bitbase, with win = 1, draw = ½, loss = 0 and ε = 0. For a practical comparison, specify the opponent, continuation players, time charged and memory left to those players. Two ways of finding the same move can leave different continuations affordable. A deeper engine's estimate can be evidence about `Q`; leave uncertain comparisons unresolved.

Suppose that at submission a player can use only a description `z`. Let `C` be the situations giving that description, with moves expressed in common coordinates. A single answer works throughout `C` exactly when **the intersection of all their acceptable sets is nonempty**. If a legality test or a fallback distinguishes members, include it in the computation.

For a distribution over `C`, the least average loss from having to choose one common legal move is

```text
E[max_a Q(x,a) | C] − max_a E[Q(x,a) | C].
```

The first maximum has the legal choices at `x`; the second has only moves legal throughout `C`. With no common legal move the player must distinguish cases. For the three equally weighted examples, the best fixed answer wins twice and draws once: **⅙ of a game point lost on average**. One binary distinction removes the entire loss on this set. This is a bound on a specified restriction. An unrestricted player can read the board, and the cost of computing a useful distinction remains open.

This also identifies a trap in an information-only view. A description could be “the move to play.” Its output fits in a few bytes. All the hard work of *obtaining* it is missing from that accounting. Conversely a very detailed board description is cheap to keep, yet expensive to interpret. Any claim about economy must charge for finding the answer, recognizing exceptions, and using it.

## What counts as a player

On each turn a program gets the legal history available from the start, its available clock information, and whatever it has retained. It spends time and leaves three consequences:

- **A move**, which changes the replies the opponent can choose and the positions we may have to play.
- **A remaining clock**, which changes what we can afford on those continuations.
- **Retained information**, which can help or mislead us even when we play the same move.

The goal is expected game points over starts, colors and opponents. I use the [release protocol](../../heracles/review/measurement/v35/speed/final33/plan.md) as the operational benchmark: cyclic 40 moves in two hours, fresh color-reversed pairs, book and pondering off, full games on the emulated Plus. The opponent for a direct gain claim is frozen 3.6. Transfer to different opponents and shorter clocks is a separate question. A known drawing defense still matters even if a particular opponent rarely finds it.

The entire player must fit a 7.8336 MHz MC68000, 4 MiB total and one bootable 800 KiB disk. **[Rule revised 27 December](../boot/README.md):** the disk must boot an unmodified Plus; the original requirement to include System 6 and the Finder has been lifted. Offline work can be extensive. It reaches the board only through what fits on disk, what can be constructed at startup, and what can be computed and retained during play. Charge instruction fetches and memory traffic, peak live space including stack, and setup on turns where a facility turns out to be useless. The [5,120 free disk bytes](../../heracles/releases/3.6/engine.json) describe the incumbent; a new player can replace existing allocations.

No tree, depth, numeric evaluation or particular unit of work is required by this formulation. Even “one position” is an incomplete unit for judging a clocked player. [The match record and earlier reversals](diagnosis.md) illustrate why.

## What would change my mind

My leading suspicion is that the expensive part is recognizing **when an apparently adequate move has an exceptional reply requiring a different decision now**. The cost of finding the exception and the cost of checking all the other cases must both be paid. A competing explanation is that most remaining game points are lost through many small errors in judging ordinary positions, with few decisive exceptions the Plus could afford to detect.

Imagine giving the player one free fact about a candidate it already considers. In one case name the strongest objection without giving its value. In another, correct the value of a continuation the player already investigates without naming any new move. A control gets an equally plausible but unselected reply. A large benefit from the name alone would point to trouble finding the right question. A benefit only from the corrected value would point to trouble answering it. Neither intervention helps much if the player never considers the move that would save it.

These gifts would diagnose opportunity only. They need independent grading, matched costs for using the information, and a common sample that includes ordinary positions where the advice does harm. If retaining or erasing earlier analysis reverses the result, the relevant unit may span several turns.

These are open questions. The [diagnostic comparisons](diagnosis.md) specify what the alternatives predict and where the existing evidence stops.

### Scope and reproduction

This is the pre-review statement informed by the repository, including the previous agents' suggestions. The initial formulation involved no external reading, new matches, training or changes to the player. The examples are retrospective, unsuitable for confirmation. See the [subsequent evaluation tests](../evaluation/README.md) for how the evidence changed the priorities.

From the repository root, with Python and `chess` (tested with Python 3.13.3 and `chess` 1.11.2):

```sh
python -B research/formulation/check.py
```

The [checker](check.py) enumerates legal moves and replies for the examples, reads the shipped table and verifies its expansion against the recorded digest. It also recounts the published match log used in [diagnosis.md](diagnosis.md). This checks the table interpretation; it does not independently solve the ending. Source checkout `4f792d212e14bdd734703b420164682a8594305a`, with existing local changes. The inputs are tracked, and no random sampling is used.
