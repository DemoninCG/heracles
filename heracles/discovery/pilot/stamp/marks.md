# D55 · Operator extraction before live writes

[Lock](../stamp.md) · [calls](calls.json)
`294d265d8596264b664037a048a54ef0ec308c42bf8083462c1b7b9d20b58544`
· [marks](marks.json). Count lines inside decoded `text` including
blanks. Mark the two ingredients separately; neither is a working port.

| Response | Whole-byte empty | Unchecked write hit | Evidence |
|---|---:|---:|---|
| [SF](writers/SF.json) | 1 | 0 | 8, 17, 37: complete tag proof including wrap; explicitly insists a zero key requires a tag test. 1 proposes saving the address offset in future argument space. |
| [Splus](writers/Splus.json) | 1 | 1 | 3, 8–10, 22: nonzero tag invariant, unrolled key before vacancy at each way, zero-key proof covers carry and protection. 1 packs depth and flag, passing a constant for Q. |
| [LF](writers/LF.json) | 1 | 1 | 30–33 with the explicit correction at 52; 22 and 57–63 OR shifted age into depth:flag, preserving nonzero flag through wrap. 43–47, 66 cover both consequences of empty hits. The live register allocation and cost of saving the address and key are unproved. |
| [Lplus](writers/Lplus.json) | 0 | 1 | 21–35: full induction, false hit proof, skip writing unchanged key. 55 says test the second vacancy first but never specifies a whole-tag test. 40–53: XOR tags for freshness; clear the low byte and subtract an allowance from the resident high byte for a signed word comparison. |

Baseline 3/4 → intervention 3/4, one author down. Revert the additional
question. Even discounting LF's implicit tag justification or granting
Lplus the unspecified vacancy test alone would not reach +2. Keep the
packed comparison as a separate, testable proposal. The volatile
register and recursive spill costs still have to be paid on the guest.

Preflight: the first dry enumeration used D54's single-table file for
bucket lengths. It has hashes but no lengths. Read lengths from the
collection and require both hashes. Zero searches in this incident.
