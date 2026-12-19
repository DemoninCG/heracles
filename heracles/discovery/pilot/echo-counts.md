# D44 · Correct the accounting reference

The first offline result build (`echo_score.py` SHA-256
`e590de1102723502774d79da55244bfcba1414f22732403d67595ed6ce028471`)
passed parity, then stopped at the charge assertion. No result written.
The constant 21,014,788 was the actual count in D21's **different
network** [dense oracle](tail/oracle.json), not a fixed cost of 299
searches. Four later entries in the human cost ledger inherited it.

| Submitted counts | D21 | SprintAD, W and G |
|---|---:|---:|
| Ordinary | 5,734,400 | 5,734,400 |
| Cap 64 | 1,048 | 1,048 |
| Cap 1,024 | 15,448 | 15,448 |
| Cap 16,384 | 238,413 | 235,096 |
| Late | 8,799,516 | 8,799,516 |
| Second | 6,225,963 | 6,162,060 |
| **Total** | **21,014,788** | **20,947,568** |

The 13 D32, D37, D39 and D40 handoffs report parity on all 203
SprintAD cases; the second block adds 96 SprintAD cases. Correct those
ledger totals. Use the sum of actual submissions from the named oracle
and check against **both** strict records. The timed streams, locks,
votes and earlier machine decisions stand. No additional guest runs.
