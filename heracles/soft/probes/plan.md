# P17 · Choose the compiler inputs too

P15 and P16 both spent seven compulsory compiles identifying scopes.
That makes them easy to understand but leaves duplicate local
configurations. Can the optimizer spend fewer actual compiles on
the **same fixed program menus**, learning the scopes and collecting
donors together? Keep every stock price decision fixed. No guests,
new builds, requests or players. This is an offline compiler-query
experiment on existing public data, not a new holdout.

## Hypothesis

For each output function separately, hypothesize a set of relevant
switches. The response to an input is its opaque normalized image.
**If** every local configuration has a different image and all
ignored bits are immaterial, two observed responses coincide iff
their input masks agree on that set. Under this *extra* assumption,
start with all 64 possible relevance masks per function. Compare the
first two opposite corners, then adaptively choose the next compile.
No static caller names, source expressions, costs, bit-group sizes,
or previous partition as hints. Check the assumption against every
actual compiler object afterwards. Report every erroneous inference.

For each proposed probe the response is either equal to an earlier
image or new. For an uncertain function use the remaining masks
uniformly, grouping them by that answer. Score the probability that
two independent hypotheses predict different answers. Sum over the
uncertain functions. Compare this information-only rule with the
same score divided by one plus the expected number of repeated
answers (including already certain nonconstant functions). Maximize
score, then prefer fewer expected repeats, then smaller numeric key.
Reject probes separating no remaining hypotheses. Stop at unique
masks or contradiction. Once identified, use the P16 two-region
minimum donor completion. Count both probes and the additional
donors. Compare with P16's singleton probes plus the same completion,
and with supplying the true partition for free.

Test both fixed 64-choice menus and all 720 permutations of switch
identities per menu. Reuse a decision trace only under identical
response equality tables, ignoring permutation of output functions.
Compare mean, worst case and counts winning/tying/losing against
singletons, plus measured CPU of selected compiler invocations on
the original P16 labels. Report identification vs completion costs,
and Python analysis time separately. Require every normalized
function image and every decoded compiler object on the original
labels to be reconstructed from actual chosen donors. Count a
strict mean compile reduction only with zero reconstruction losses.

## Counterexample: an edit needs permission

Artificially make one edit effective only with another enabled.
For each of the 30 ordered knob pairs per original menu, evaluate
the actual compiled input `x` with the dependent bit removed when
its prerequisite is absent. This is an adversarial reindexing of
real code, not a new player family. Hide the prerequisite from the
learner. Count contradictions, incomplete coverage and silently wrong
partitions, including whether a proposed set of local donors would
give the wrong output on any of the 64 requests. Compare singleton
discovery. Then reveal the effective masks explicitly. This last
case is a control for encoding known dependencies, not evidence
of discovering them. Never accept inferred scope as a semantic proof.
Use the shared guard, power-saver, nice 15, private output only.
