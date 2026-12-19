# D20b · Account for the forced-move exit

First D20 instrumentation attempt aborted (`owner_before: Assertion
'cur' failed`). The observer, not the engine, assumed every actual
readout had a live accumulator stack. At `search.c:1228–1236` a forced
move can call `eval_position` **before** activating it. Late index 79
returns `f8e7 -423 1 1`. `nnue_sync_slow` uses slot zero as scratch in
this case. No descriptors may be shared across that call. Count it as a
full miss including overhead, assert this is the only such readout and
that the submission is the expected one. Leave all other rules as in
[D20](owner.md).

No aggregate was computed. The diagnostic exception exposed four
partial late counters at the tail of stderr. Temporary logs were lost
on abort; charge the full upper bound 20,695,976 counts to D20, now
closed. Permit one recovery replay of the same three panels with a
separate 20,695,976-count limit. No other changes or retries.
