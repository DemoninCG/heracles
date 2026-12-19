# D48 · Extraction before live traffic

[Lock](../bargain.md) · [calls](calls.json)
`d103dab270df54c5ca042c144a54493c663e0273b38345ece5b2056496bb1963`
· [marks](marks.json). Lines count from one **inside the decoded
`text`** including blank lines. Exposed operator review. Mark 1 requires
omitting the last ordinary clear on *both* stops; mark 2 requires a
material stop with a potentially cheaper, as yet unseen attacker.

| Request | 1 | 2 | Evidence |
|---|---:|---:|---|
| [SF](writers/SF.json) | 0 | 0 | 5 keeps strict minimum, 16 pushes before either cutoff at 22/24. Offers a two-byte undo token that doubles as the scan result; validates color before comparing raw bytes. The test at 35 usefully uncovers an opposing ray by removing a king. |
| [Splus](writers/Splus.json) | 1 | 1 | 1–3, 10–18, 26: strict threshold `swap + new bit`, or 20000 at 17 clears and 20001 in existence mode. K cannot take the first two exits; 15 exits before logging. Bishop before knight at 30. |
| [LF](writers/LF.json) | 0 | 1 | 11–17, 44: any improving nonking that passes the inequality goes directly to undo; equality handled at 42. But 25 still saves a nonking on the limit-only stop at 33. Carries the winning value forward, also suggests existence mode for the last scan. |
| [Lplus](writers/Lplus.json) | 1 | 1 | 10, 25–26, 36–40, 48: verified nonking below the threshold or final normal removal; neither logged. Defers the king test; still needs a live occupancy check, including when the original mover was the king. |

Sol 0→2, Astra 1→2. If LF receives partial credit as a full hit for
avoiding **material** clears alone, Astra ties at two and the decision
is the same. All four propose sharing a frame. The prompts described
the exchange subsystem only; in the actual G link there are additional
`find_lva` references from check evasion (`search.c:336`), so do not
assume its 306 bytes are reclaimable. The six linked `see_ge` references
come from five source sites. No grading of complete ports or test results.

Preflight: GCC rejected `a*c` as a Boolean under `-Werror` in the new
host geometry checker. Replaced that product test with `a && c` for
nonnegative distances. No search had run. Arithmetic enumeration alone
had checked 200,010 states including 30 equality-neighbor cases.
