# E01 · Added decision backend, before scoring Gemini

Requested after D01 orders and D02 Jev results. Repeat **the exact D01
questions and options** on Google Gemini Decision 2, using its named
OpenRouter endpoint (not `latest`), no fallbacks. Also run the paired
D02 change unmodified. Same limits, no source or author proposals sent.
The transport probe returned `READY`, billed $0.0000074, 74 tokens,
`google/gemini-decision-2-20261215` via Google AI Studio. Keep the
per-request served model in addition to the name requested.

The [Decisions API](https://ai.google.dev/gemini-api/docs/decisions) sorts
choice keys. Reordering the JSON choice array alone wouldn't test slot
sensitivity. Here the plan-to-ID mapping and the order of the menu *in
the input string* both change. This is the same compound sensitivity
test for all backends. Do not compare Jev's reported confidence to
Gemini's as if they used one scale. Keep D02 exploratory: case D had no
headroom for Jev before the question change.
