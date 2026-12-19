# D62 · Both prompts reached the ceiling

Operator grading before builds. Numbers refer to lines of the decoded
`text` field, starting at one. First mark for ordinary count + stop
path, second for the repeating code and all readers. See also the
[entry argument](entry.md).

* [SF](SF.json) 3–13, 21: ADDQ.B 4, BCS, gate the test. 1, 11–21:
  increment **blocks**, then shift left six unsigned for all count
  reads. Unused high bits drop out, B&7 tests multiples of 512 even
  through logical wrap. A distinct cold representation.
* [LF](LF.json) 16–35, 70: ADDQ.B 4, BEQ, branch back or return zero
  from the stub. 6–12, 42–68: advance the base by 64, decode the byte
  only at arbitrary reads. The short branch and nominal price assume
  stub placement; the production trial can use a word displacement.
* [Splus](Splus.json) 3–12, 22–24: ADDQ.B 4, BEQ; stopped exit only
  from the cold path. 1, 14–24: base in nodes and exact decode.
* [Lplus](Lplus.json) 16–37, 66: ADDQ.B 4, BEQ; test stopped only in
  the stub. 5–12, 41–64: same node base, reader and wrap semantics.

**4/4 vs 4/4.** Zero vs carry are equivalent on this reachable orbit.
One common fast mechanism, two full representations. No extra prompt
in the next rehearsal. All four answered an assigned, exposed problem;
none supplied a new ordinary path outside the operator grammar. Keep
SF's shifted block count as an untested alternative. D63 uses the
two operator codes, and no block-count port.
