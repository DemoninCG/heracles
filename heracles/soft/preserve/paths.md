# P12c · Falsify the mask at a real continuation

Follow-up to the sealed P8 analysis and P9 holdout. The seven-step
static witness against transferring AB's D5 exemption ends at a
computed jump; it does not establish a use. The new caller has 13
`jmp %a0@` sites reading a frame token. Two potential destinations
start with `cmpal %d5,%a4; bge`. Does an **executed** path actually
consume the old D5 there? Even one path refutes an unconditional
dead-register claim. Do not change guest instructions or values.

Use a fresh private P6 interpreter on P9 `77` at P9b's short limits.
Check all recorded executing PCs, clocks, counts and submissions against
the sealed pilot. Start at every direct private return and retain the
actual D0 zero/nonzero result and instruction sequence through computed
jumps until the next opaque operation. Check ordinary CFG edges, token
destinations and the immediate branch outcomes, including the unused
sites statically. Count each hit and charge zero speculative savings
across a remaining barrier. Cross-check forward kills against backwards
demand on each path. No H64 full or H112 search here.

Compare the original masks to a static split at the immediate result
branch, and to an oracle knowing each individual executed path. Also
price using the intersection of observed dead sets per site and per
site + answer. Even the path oracle keeps the barriers, charges both
directions of MOVEM at 16 clocks and assumes free routing and advance
knowledge of the result. Record costs before deciding whether to pursue
a real ABI change. Observed dead sets are never proofs. Same private
builds, nice, power, thermal and CPU rules as P12.
