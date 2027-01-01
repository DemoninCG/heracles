# Was the extra observation worth asking for?

08:16 UTC · after measuring the [first value tables](value-plan.md). Guard on the 11.91% highest-value measurement calls by the full board-state bins gave a reduction of 2.257 errors per 100; using it on all eligible calls gave 2.342. This is encouraging but may be answering the wrong economic question. An observable bin where H is wrong very often might favor the opposite answer **without querying Guard at all**.

## Price an observation after allowing the cheap program to act

Use the earlier bins `z` of phase, H, material minus H, and signed gap. For each askable device (Risk or Guard), let `B` be the single bit it will supply. Choose whether to stand. The desired tactical outcome is `Y_S` and an H capture would settle the question when `C_H=1`. Define

```text
m_b(z) = E[(2Y_S−1) · (1−C_H) · 1{B=b} | z].
```

`m_b` includes the probability of receiving reply `b`. It is the reduction in errors from choosing yes instead of no on that part of the bin. With no query the best choice is the sign of `m_0+m_1`. With the reply the best choice is the sign of `m_b`. In both cases keep H on an exact tie. Consequently the extra value of the observation under this loss is

```text
max(0,m_0) + max(0,m_1) − max(0,m_0+m_1)
  = (|m_0| + |m_1| − |m_0+m_1|)/2
  = min(|m_0|,|m_1|) when the signs differ, otherwise 0.
```

This is an exact formula at known probabilities, allowing inversion of a systematically misleading response. A perfectly predicted correction can have large value over H and give **zero reason to compute the graph**. It suffices to store one of four actions per bin: yes, no, pay and use the reply, pay and invert it. H can be represented implicitly since the signed-gap bins separate negative from nonnegative. Under a uniform query price choose bins by decreasing extra value and omit bins with zero estimated value.

## Transfer check

Use the same `fit` misses, 128-observation shrinkage toward signed-gap means for the two signed masses, then the same validation and measurement misses, already exposed in the first test. Freeze 1/8, 1/4 and 1/2 expense prefixes by fitting mass plus the unrestricted positive-value set. Include H, always use B, the best cheap predicted bit without querying, the previous H-value selector with H on omitted calls, and a uniform purchase at the same measurement rate. Assess both `D_H` and `D_A`. Report the frequency of answer changes, queries and inversions, and the value of querying **relative to the fitted cheap rule**. Use six-ply clusters. This diagnostic is separate from applying changed scores in games.

Before games, decide how the binary answer is translated into a score, what to do on open windows and whether to cache any altered value. Never assume that minimizing the fixed decision loss maximizes game strength.

08:34 UTC · Added a stricter retrospective control. A policy taking a random fraction of the requests can avoid paying whenever the two possible replies would induce the same decision. Compare a selected prefix with uniform thinning of the **actual purchases** of the unrestricted informed policy to the same measured cost. This makes the unrestricted policy tie its own control exactly. Include sampling variation of both the numerator and denominator of this thinning ratio.
