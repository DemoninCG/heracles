# D58 · Encode the empty option

After [design](spill/design.json)
`3be71e8fd531e7b83cf48a1fbfb4a06196e440edc4668f6fbea8384996cae45c`,
before seal or transfer. The initial offline `spill_score.py`
`fb16add7f4736a598cc8c375c816b918291ae4e0477931680d6595020e1ee039`
passed the design record and interval checks, then `best("events")`
raised `KeyError: 'events'`. Both sections lacked that field **only
for PASS**. `Counter` reads a missing item as zero but converting to
`dict` keeps only explicit items. PASS had no calls to `opportunity`.

Pass an empty interval list for PASS in each decision just as for
an empty physical subset. Require zero events, coverage and cost.
For the original source remove the two lines mentioning `bag["PASS"]`
and `out["PASS"]` from the corrected scorer. No further searches or
result changes to the design capture. A separate dry compilation
before collection found different `__FILE__` strings from temporary
include paths. Relative generated includes reproduced the binary
across two roots before either block.
