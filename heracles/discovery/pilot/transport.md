# D14b · Transport exception, before reading the one returned design

The first [anchor batch](distinct/anchors/manifest.json) failed at
transport. The first three requests reported `ModelNotFoundError` within
0.159 s. The fourth, QS, succeeded on the same Sol ID in 60.181 s. Both
IDs still list active with medium effort. Cause unknown. No forks had
run. Keep D14 as incomplete, including all three failures and charges.

For D14b only, reissue exactly the three failed **request hashes** once,
no fallback, and carry forward the one successful anchor without resampling.
Then make the original eight fork calls in their locked order. Same model
IDs, prompt builder, formulas, tasks and decision rule. Stop on another
failure. Count 15 actual requests across both rows even though there can
be only 12 designs. Do not infer a reliability or cost win.
