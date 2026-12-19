# D11 · Composition and a second workload

Lock after the D10 ordinary runs and state differentials, before building
the combination. Use one actual disk with D03 rotation, D09 DBLT and D10
G3, all on SprintAD. No training, new scheduling or selection among
combinations. Prediction from the two independent code regions: 8,195
ordinary ticks and 10,146 late, within 0.05 percentage points each.
Test the whole package, including any link effects. Count incremental
costs against the two component runs. Require the same C oracle, boot
table, linked codes, full handoff, interpreter and installation gates as
in D03/D09/D10. Lose the package if it fails parity or is slower than
either part on either primary suite.

Additional check: use the last 96 **distinct** FENs in the public 1,024
integer fixtures, excluding all FENs in the ordinary trace file, in reverse
file order. Cold starts, 65,536 counts, JIT. Earlier pilots saw these
for evaluation, not as this timing workload. Compare the clean reference,
D09 combined, D10 G3 and this disk with exactly the same host trace and
stops. Require >0.75% aggregate saving over reference and faster than
either component. This is a workload check; sampling, hardware, families
and games are not independent confirmation.
