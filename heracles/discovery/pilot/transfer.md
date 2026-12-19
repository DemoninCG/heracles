# D09 follow-through · lock before SprintAD picker builds

`F-inventory-L` beat historical F by 2.109% on ordinary roots, and its
matched scalar rival by 0.715%. Today's scan still does 41,499,756
comparisons. The optimistic 414,997,560 clocks (~0.472%) clear the 0.25%
gate. Reuse SprintAD's existing external ABI and exact winning pointer
(`lea -2(a0),a3`, not a one-past pointer with a later correction);
change only the loop control from BGE/DBRA to DBLT/BGE/DBRA.

Prediction: save 10 clocks per comparison that doesn't set a record; pay
12 extra on each of 6,399,975 improvements; pay an extra taken BGE on
the final comparison if it's not a record. 5,869,033 calls, 1,077,513
singletons. That gives 226,282,910 to 274,198,110 nominal clocks or
about 0.257–0.312% ordinary. Compare **picker alone** and **picker plus
the D03 rotation** with the fresh reference. Use the same ordinary/late
and interruption checks and floor as D03. Attribute the second change
by subtracting the rotation-only run. Do not infer a hardware or playing
benefit. If the individual or combined rewrite fails, keep that result.
