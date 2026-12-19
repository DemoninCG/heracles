# D55b · Clear the load destination

[Original lock](stamp.md) · [failed first batch](stamp/failure.json)
`cdece97103210f3e2530a57e0ff9c3bf72a3983b33faface10149550fdc6307f`.
Stop at 22,261,808 host counts, 12.176 seconds. The three timing
suites, R pair and Y chronology completed correctly. On the very first
leg the Y sparse repeat kept `f8g8` but returned −209 / 143,972 counts
instead of −216 / 130,164. No writer assertion failed.

`relay.c:unpack` requires a zeroed destination for every snapshot. D54
loads two distinct BSS slots once each. `stamp.c` reused `saved[0]`
in the same process without clearing the previous TT. Y therefore
started with 2,255 additional R buckets (4,599 R, 6,331 Y, 2,344
common). Neither the board nor a new call to `reset` clears `saved`.
This is different from changing physical work on an unobserved slot:
the request streams themselves differed. D54's plain Y endpoint is
an existing clean control.

Keep the original sources, marks, tests, thresholds and budget. In
the temporary build clear the TT destination before **each** unpack;
check that the occupied count is exactly the serialized count. Permit
a single-side input on leg zero to avoid paying again for R. Reuse
the three suite records and first R comparison. For Y require all
six chronological per-case hashes, counts, iterations and hints to
match the first run, then complete agreement for the corrected sparse
replay. Reject any other discrepancy. Record a new input hash and
separate digests for the two parts of this leg. Also bound depth
requests by their original work plus 64 counts as an abort guard.
Charge both the discarded 143,972 and the duplicate 626,600: planned
135,857,136 counts including the incident. No retry if this fails.
