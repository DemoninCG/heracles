# P13c · Prune a component before knowing how it will be packed

Retrospective follow-up to [P13b](size.md), on exactly the same
linked products and proxy objective. No new guests. Test a more
aggressive rule than grouping identical text residues. Also ask if
one can dispense with the 49 mixed-caller calibration images. We
already know the 15 rows and columns containing `0` identify the
same alignment constants. This is a reconstruction test.

For a component, let `t` be its raw text delta in **one** object,
`r` its separate relocation-byte contribution and `c` its additive
cost. Assume integer sizes, inner alignment `a` dividing outer
quantum `q`, and the P13b separability assumptions. Compare A to B
with every possible fixed sibling and base placement. Rounding each
object up to `a`, then their sum to `q`, can increase a signed
difference `d = t_A − t_B` to at most `q ceil(d/q)`. The bound
is attained when B ends exactly aligned at both steps. Thus:

```text
worst_size(A − B) = q ceil((t_A − t_B)/q) + r_A − r_B
```

Prune B if a no-slower A has worst size ≤ 0 and always wins the
lexicographic tie break (cost, size, key). This is a universal
**substitution** rule even if caller or kernel inputs are fixed
later, provided that A and B are alternatives at the same free
choice and satisfy the same semantic obligations. It assumes no new
branch widening, compiler interactions, changed relocation codec,
or other non-additive terms. Use separately per component; never
round deltas across two unclosed objects together.

1. Learn the layout on only the 15 P9d axis images, use just the
   six single-primitive changes and shared P8 original with them.
   Try to recover every real product size and proxy price. Report
   full reconstruction errors, even if the winners are unaffected.
2. Compare the formula with independent exhaustive inner and outer
   alignment offsets, including signed differences. Also test all
   attainable contexts by **fixing any subset** of the four axes.
   No data-dependent changes to the pruning rule.
3. Repeat the P13b selection comparison, and count points retained,
   pair comparisons and products scored. Compare application to
   all four single-axis menus vs closing the two object groups and
   pruning again before the last join. Check every budget against
   brute force. This tests reduction in work, not new speed in chess.
