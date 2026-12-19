# D35b · Read the entire audit footer

[D35](bridge.md) stopped at the first trailing row of numbers. Both
observer jobs completed and were saved. The reader expected **only**
named rows from `audit_report()`, which also prints three unnamed rows
of eight draw counters. Checking the unknown lines exposed the historical
audit footer, already part of D12. Removing just the new V and Q lines
reproduced both old stream SHA-256s. No new grouped prices or selection
had been computed. No second-workload job was started.

Keep the records and the charged 5,734,400 + 8,799,516 counts. Resume
from them, checking all eight footer lines and the original source by
reverse diff. Original `bridge.py` `404998c7fc32fecf8f70f61786a4f9c688dafd51c0d855fe2230d751c8c841a3`,
`ordinary.json` `4281f02722fcabb2f65214c3d8d3e1e7275caa48c9a57529d83d5da15ec90681`,
`late.json` `827f8fe0864a9a5543f19dcbdd305813eab229effd268dde755f2e6e38bf390a`.
Seal the resumed choice before spending the remaining **6,162,060**
counts once. Same instrumentation, policies, comparisons, rules and
thresholds. No new inference or trials in this correction.
