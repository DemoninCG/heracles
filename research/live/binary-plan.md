# Could the stronger evaluator answer just one question?

05:32 UTC · after Screen A. The Q → Q score alone delivered 86.72% at 16,384 counts. The unavailable part is the 98 MB teacher. Which distinctions does its caller need? The most frequent Q windows compare consecutive integers. There, at first glance, the player needs just a single bit.

## The fixed-game argument and why it could fail in chess

Orient each position to the player to move. Let `h` be a legal stand-pat score in a fixed game and `v = max(h, max_m −v_m)`. The threshold question `v ≥ b` has this exact recursion for integer scores:

```text
Is h ≥ b? If so, yes.
Otherwise, is there any child for which the answer at 1−b is no?
```

`−v_m ≥ b` is equivalent to `v_m < 1−b`. By induction, one bit at each static stop suffices for this threshold on a fixed tree; omit the first question in check, and handle forced outcomes directly. With alternative replies fixed exactly, every such comparison is necessary in some game: set all other choices at that node below the threshold and construct the rest of the path so it decides the answer. A single bit for one threshold need not answer another. A general score may be valuable precisely because the next threshold is unknown.

The cheapest edit of integer H producing S's bit leaves H alone when the bits agree, otherwise moves it to `b` for yes or `b−1` for no. Any other answer in the same half-line gives the same fixed question at the root. In a real search these are different experiments. The returned margin influences aspiration, transposition entries, the work spent on the remaining captures and which moves will be reduced. Even after an earlier pass, the search may ask about the same position from a different window. Can it afford to discard the rest of the score?

## Live tests

Keep H in the raw cache and the four-role writer convention. These interventions can affect **only Q-written scores being read in Q**. A non-null Q window is called open if `beta > alpha+1`. The first qualifying read of each eligible cache lifetime pays for S *on the writer board* and may reuse that teacher value; transformations at a read see its actual window. Count the purchases, queries, threshold conflicts, and their directions. No purchase is charged where the policy can skip based on H or the window. The saved inputs and the teacher both remain host instruments.

| Policy | Narrow window | Open window |
|---|---|---|
| `qfull` | S | S; must match `r8` |
| `qbits` | Cheapest edit preserving S's bit | S |
| `qthin` | Cheapest edit preserving S's bit | H |
| `qveto` | Only undo an H cutoff when S disagrees | H |
| `qgrant` | Only grant a cutoff refused by H when S cuts | H |
| `qopen` | H | S |
| `qsmall` | S change limited to ±64 from H | Same |
| `qmargin` | S when bits agree, H on disagreements | H |

`qmargin` and the bit treatments intentionally separate numeric margins and changes to the immediate cutoff; they will reach different later states. A combined treatment is not the sum of its parts. No live check relies on a correct minimax interpretation of a selective bound.

Evaluate all on the exposed 512 development histories at 16,384; verify the `qfull` identity. Reuse same-history grades as in [the development plan](dev-plan.md). At 16,384 use the same complete paired `screen` set as Screen A for `qbits`, `qthin`, `qveto`, `qgrant`, `qopen`, `qsmall` and `qmargin` against H. Compare `qbits` against `r8`, `qthin` and `qopen`; `qthin` against `qmargin` and H; `qveto` against `qgrant`; `qsmall` against `r8`. No early stops. Estimate game score and differences with six-ply clusters, and report actual costs. Assess the feasibility of a simpler second opinion if restricted questions retain useful value.
