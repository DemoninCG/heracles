# Five questions for a slow chess computer

These are optional examples. Start with [an observation of your own](README.md) if you have one. The most interesting result may be a sixth question that makes the first five unnecessary.

## 1. Can one calculation refute a whole family of moves?

White to move:

```text
4r1k1/5ppp/8/8/2N5/8/R4PPP/6K1 w - - 0 1
```

White has **27 legal moves**. After **14** of them, Black has `…Re1#`. What information do those 14 positions share? How much work should it take to identify all of them?

One possibility: a single 32-bit register can hold one bit per candidate. Try deriving masks for an open e-file, legal rook move, check, and absence of an escape, capture or block. `1.Nd2` permits `…Re1+` but creates `2.Nf1`; `1.Ra8` pins the rook; `1.Kh1` still loses to mate. A rule based on distance from the king misses important cases.

**First test:** enumerate the replies independently. Demand zero false mate claims, measure how often a useful mask covers multiple candidates in ordinary games, and charge for constructing it. Compare against trying the same refutation first in each child. The ambitious step is to carry sets of boards through several plies, splitting only when their defenses diverge.

Compare [relevance zones in game solving](https://arxiv.org/abs/2510.00689) and the [earlier proposal for near-transpositions](../docs/AGENT_DISCUSSION_ROUND_TABLE.md#17-technical-bets). Here the engine would explicitly compute which moves preserve a proof.

## 2. Can you prove that A is at least as good as B without scoring either move?

Consider two moves A and B that each leave the opponent a legal reply. Suppose **for every reply to A there exists a reply to B whose continuation is no better for us** under optimal play. Taking the minimum on each side proves A is at least as good. One reply to B may cover many replies to A.

Can a transformation of the board supply that correspondence cheaply, all the way to a known outcome? Start with king and pawn versus king. Check comparisons within that domain against the [existing win/draw bitbase](../heracles/engine/kpk_data.h). Look for the smallest zugzwang that breaks a proposed transformation. Count how often the method can discard a move after charging for finding and checking the correspondence. Keep an explicit “unknown” result.

## 3. What is the most valuable question to ask with the next millisecond?

Imagine a player whose basic actions are to challenge a proposed defense, test an escape, or look for a better candidate. Its job is to minimize the loss from the move it will actually submit if interrupted. A line can be uncertain and still have no bearing on that choice.

On small game graphs with hidden leaf values and known inspection costs, derive the optimal next query under a fixed budget and an explicit prior. Keep the opponent adversarial. Compare with deepening every line and with choosing the most uncertain line. Can a tiny integer rule recover most of the benefit after paying for the rule itself? [Russell and Wefald](https://ijcai.org/proceedings/1989/53) offer a starting point.

## 4. Can the engine reason in plans that last longer than a ply?

Model a pawn race as two interacting processes. Each advertises a promotion deadline and a small set of events that can change it: a check, a capture, a blocked square, a spare tempo. Could a player solve ten moves of a race by calculating which events can occur first?

Start with separated passers. Find two positions with identical summaries but opposite outcomes, then identify the missing fact. Compare the cost of refining the summary with playing out the race. A useful result could be a precise condition under which two parts of a chessboard can be solved independently.

## 5. What can a tiny program learn to *do*?

Use offline computation to discover a short program that takes a position and emits a candidate plan, the opponent's strongest objection, and a test for when to abandon it. Design its instruction set around cheap 68000 operations. Ask which parts can be generated once at boot and which must change with each move.

Start with one tactical family. Hold out entire game families and test against quiet defenses. Give a direct move predictor the same disk space and guest time. Does the ability to challenge its own proposal save games? The [recursive evaluator trials](../heracles/recursive/README.md) show how often a promising local correction disappeared when the whole player used it.
