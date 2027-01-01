# The question a tactical score can actually settle

06:09 UTC · 27 December 2026 · before collecting these questions. [The binary experiments](../live/binary-plan.md) ask what happens if the teacher supplies the correct bit at each narrow stand-pat test. [The local experiment](../live/questions.md) recovered nearly every answer using that bit. These observations leave open which bits a small program should learn.

At an ordinary tactical position with threshold `b`, let `A` denote the comparison `stand ≥ b`. Let `C` be true if some legal tactical continuation already settles the question favorably. In a fixed tactical game,

```text
answer(A) = A or C
answer(1) − answer(0) = 1 − C.
```

Even a perfect imitation of `A` has no direct value for this decision when a winning capture exists. An easier decision may be **whether any satisfactory move exists**, even if the stand pat itself is bad. Granting a cutoff then saves work, at the price of losing the witness to a useful move in the next iteration. Conversely if no satisfactory capture exists, a bad stand-pat cutoff can hide the whole difficulty. The selection bias matters: when H already cuts we never find out whether there was such a capture.

### Counterfactual labels

Use the same four-ply game and fixed generator order as the [one-bit test](../live/questions.inc), with **delta pruning off**, SEE in place, both kings unchecked at the request. Ignore the first stand pat, and determine `C` anyway. Do this for H and for static S in the descendant searches, obtaining `C_H` and `C_S`. Compute the corresponding direct bits `A_H` and `A_S` and the answered bits `Y_H` and `Y_S`. The shadow games never change live play. Keep the H/S static scores, window, phase, material, mover, most recent move, actual live return and the board for each sampled request. The horizon, lack of TT, no live history updates and ignored delta rule are substantial restrictions.

**Data.** Use all original H histories in the frozen [readout fit, validation and measurement partitions](../readout/data/manifest.json) at 16,384 counts. Select one quarter by a deterministic hash of the root key and occurrence. Focus on genuine H stand-pat uses with a one-point window, phase >6, `|beta| ≤ 2000` and `|H−beta| ≤ 160`. Keep ordinary cached occurrences as well as fresh writes. This subset excludes material-only bounds (gap at least 560) and the parent shortcut that jumps past the ordinary 68000 stand-pat test. Include null-search paths because the proposed routine can be called there. Check all submissions against H. Document the measured coverage. All paid work remains extra.

**A deployable interface.** The narrow search already reaches `.Lz_have` with `d0.w = H`, `d7.w = alpha`, `d4.w = table move`. The six bytes testing the stand pat can direct execution to a small helper. It can return H or the closest value on the other side of this threshold. No new cache entries, second score, writer marker or earlier search pass is required. Price the fast rejection path too. Before treating this as an opportunity, test exact S on these eligible requests and compare the new decision targets. A cheap proxy will need a *benefit* that pays for its extra work at every request.

Specify the fits, complexity and game comparisons separately before running them. Distinguish imitation of `A_S`, its loss weighted by `1−C_S`, prediction of `Y_S` on calls with `C_H=0`, and prediction of `Y_S` on all calls. Check whether a gain arises merely from a change of scale or from information about chess.
